from contextlib import asynccontextmanager
import hmac
import os
import secrets
from datetime import date, datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, joinedload
from starlette.middleware.sessions import SessionMiddleware

from .database import SessionLocal, create_tables, engine, get_db
from .models import Category, Menu, Notification, Order, Tenant, TenantQueueCounter, User
from .schemas import (
    AccountCreate,
    GuestOrderCreate,
    LoginRequest,
    MenuResponse,
    OrderCreate,
    OrderStatusUpdate,
    RegistrationRequest,
    Role,
    UserResponse,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
STATIC_DIR = PROJECT_DIR / "app" / "static"
templates = Jinja2Templates(directory=str(BACKEND_DIR / "app" / "templates"))
ROLE_PATHS = {
    Role.MAHASISWA: "/mahasiswa/",
    Role.DOSEN: "/dosen/",
    Role.PENJUAL: "/penjual/",
    Role.ADMIN: "/admin-panel/",
}
ROLE_LABELS = {
    Role.MAHASISWA: "Mahasiswa",
    Role.DOSEN: "Dosen",
    Role.PENJUAL: "Penjual",
    Role.ADMIN: "Admin",
}


def seed_demo_data() -> None:
    admin_email = os.getenv("ADMIN_EMAIL", "admin@kantinskuy.local").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD", "admin12345")
    with Session(engine) as db:
        if db.scalar(sa.select(User).where(User.email == admin_email)) is None:
            admin = User(
                name=os.getenv("ADMIN_NAME", "Administrator"),
                email=admin_email,
                role=Role.ADMIN.value,
            )
            admin.set_password(admin_password)
            db.add(admin)

        categories: dict[str, Category] = {}
        for name in ("Makanan Berat", "Makanan Ringan", "Minuman"):
            category = db.scalar(sa.select(Category).where(Category.name == name))
            if category is None:
                category = Category(name=name)
                db.add(category)
            categories[name] = category
        db.flush()

        demo_sellers = (
            ("Warung Bu Siti", "siti@kantinskuy.local", "Blok A-1", [
                ("Nasi Goreng", 15000, "Makanan Berat"),
                ("Mie Ayam", 13000, "Makanan Berat"),
                ("Es Teh Manis", 4000, "Minuman"),
                ("Nasi Goreng Spesial", 18000, "Makanan Berat"),
                ("Pisang Crispy", 10000, "Makanan Ringan"),
            ]),
            ("Kedai Kopi Pak Budi", "budi@kantinskuy.local", "Blok B-3", [
                ("Kopi Susu", 12000, "Minuman"),
                ("Roti Bakar", 10000, "Makanan Ringan"),
            ]),
            ("Mie Ayam Pak Darto", "darto@kantinskuy.local", "Blok A-2", [
                ("Mie Ayam Bakso", 15000, "Makanan Berat"),
            ]),
            ("Dapur Kak Nisa", "nisa@kantinskuy.local", "Blok C-2", [
                ("Ayam Geprek", 17000, "Makanan Berat"),
                ("Soto Ayam", 16000, "Makanan Berat"),
            ]),
            ("Kedai Senja", "senja@kantinskuy.local", "Gedung B", [
                ("Roti Bakar Cokelat", 12000, "Makanan Ringan"),
            ]),
            ("Kopi Sudut Kampus", "kopi@kantinskuy.local", "Student Center", [
                ("Es Kopi Susu", 14000, "Minuman"),
                ("Es Teh Lemon", 7000, "Minuman"),
            ]),
        )
        for tenant_name, email, location, items in demo_sellers:
            seller = db.scalar(sa.select(User).where(User.email == email))
            if seller is None:
                seller = User(name=tenant_name, email=email, role=Role.PENJUAL.value)
                seller.set_password("penjual123")
                seller.tenant = Tenant(name=tenant_name, location=location, is_open=True)
                db.add(seller)
                db.flush()
            tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == seller.id))
            if tenant is None:
                tenant = Tenant(user_id=seller.id, name=tenant_name, location=location, is_open=True)
                db.add(tenant)
                db.flush()
            existing_menu_names = set(
                db.scalars(sa.select(Menu.name).where(Menu.tenant_id == tenant.id)).all()
            )
            for name, price, category_name in items:
                if name not in existing_menu_names:
                    db.add(
                        Menu(
                            tenant_id=tenant.id,
                            name=name,
                            price=price,
                            category=categories[category_name],
                            is_available=True,
                        )
                    )

        student = db.scalar(sa.select(User).where(User.nim == "20241320050"))
        if student is None:
            student = User(
                name="Mahasiswa Contoh",
                nim="20241320050",
                email="mhs@kantinskuy.local",
                role=Role.MAHASISWA.value,
            )
            student.set_password("mahasiswa123")
            db.add(student)

        lecturer = db.scalar(
            sa.select(User).where(User.email == "dosen@kantinskuy.local")
        )
        if lecturer is None:
            lecturer = User(
                name="Dosen Contoh",
                email="dosen@kantinskuy.local",
                role=Role.DOSEN.value,
            )
            lecturer.set_password("dosen12345")
            db.add(lecturer)
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    seed_demo_data()
    yield


app = FastAPI(
    title="KantinSkuy API",
    description="API KantinSkuy dengan autentikasi berbasis role dan database SQLite.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "replace-this-with-a-random-secret"),
    same_site="lax",
    https_only=False,
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def issue_csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def verify_csrf(request: Request, token: str | None) -> None:
    expected = request.session.get("csrf_token", "")
    if not token or not expected or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token CSRF tidak valid.")


def find_account(db: Session, identity: str) -> User | None:
    identity = identity.strip()
    return db.scalar(
        sa.select(User).where(
            sa.or_(
                sa.func.lower(User.email) == identity.lower(),
                User.nim == identity,
            )
        )
    )


def establish_session(request: Request, user: User) -> str:
    request.session.clear()
    csrf_token = secrets.token_urlsafe(32)
    request.session.update({"user_id": user.id, "csrf_token": csrf_token})
    return csrf_token


def get_optional_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        request.session.clear()
        return None
    return user


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    user = get_optional_user(request, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Silakan login terlebih dahulu.",
        )
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != Role.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akses admin diperlukan.")
    return user


def account_payload(user: User) -> dict[str, str | int | bool | None]:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "nim": user.nim,
        "role": user.role,
        "is_active": user.is_active,
    }


def create_account(db: Session, payload: AccountCreate) -> User:
    if not payload.name.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Nama wajib diisi.")
    identity = payload.identity.strip()
    if not identity:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Email atau NIM wajib diisi.")
    email = identity.lower() if "@" in identity else None
    nim = None if email else identity
    existing_identity = (
        sa.func.lower(User.email) == email if email else User.nim == nim
    )
    existing = db.scalar(sa.select(User).where(existing_identity))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email atau NIM sudah digunakan.")
    if payload.role == Role.PENJUAL and not (
        (payload.tenant_name or "").strip() and (payload.tenant_location or "").strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Nama dan lokasi kios wajib diisi untuk role penjual.",
        )

    account = User(
        name=payload.name.strip(),
        email=email,
        nim=nim,
        role=payload.role.value,
    )
    account.set_password(payload.password)
    if payload.role == Role.PENJUAL:
        account.tenant = Tenant(
            name=(payload.tenant_name or "").strip(),
            location=(payload.tenant_location or "").strip(),
        )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def render_login(
    request: Request,
    error: str | None = None,
    status_code: int = 200,
    success: str | None = None,
):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"csrf_token": issue_csrf_token(request), "error": error, "success": success},
        status_code=status_code,
    )


def render_registration(
    request: Request,
    error: str | None = None,
    status_code: int = 200,
    form_data: dict[str, str] | None = None,
):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={
            "csrf_token": issue_csrf_token(request),
            "error": error,
            "form_data": form_data or {"name": "", "identity": "", "role": "mahasiswa"},
        },
        status_code=status_code,
    )


def render_dashboard(request: Request, user: User, tenant: Tenant | None):
    ui_role = {
        Role.MAHASISWA.value: "student",
        Role.DOSEN.value: "dosen",
        Role.PENJUAL.value: "seller",
        Role.ADMIN.value: "admin",
    }[user.role]
    context = {
        "role": ui_role,
        "full_name": user.name,
        "role_label": ROLE_LABELS[Role(user.role)],
        "email": user.email or "",
        "nim": user.nim or "",
        "seller_name": tenant.name if tenant else user.name,
        "seller_location": tenant.location if tenant and tenant.location else "",
        "accounts_url": "/admin/accounts/",
        "orders_api": True,
        "csrf_token": issue_csrf_token(request),
    }
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": user,
            "csrf_token": issue_csrf_token(request),
            "dashboard_context": context,
        },
    )


def render_guest_storefront(request: Request):
    request.session.setdefault("guest_session_id", secrets.token_urlsafe(32))
    csrf_token = issue_csrf_token(request)
    dashboard_context = {
        "role": "guest",
        "full_name": "Tamu",
        "role_label": "Pesan tanpa akun",
        "email": "",
        "nim": "",
        "orders_api": True,
        "guest_mode": True,
        "csrf_token": csrf_token,
    }
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": {"name": "Tamu"},
            "csrf_token": csrf_token,
            "dashboard_context": dashboard_context,
            "is_guest": True,
        },
    )


def admin_accounts_context(request: Request, db: Session, user: User, error: str | None = None):
    users = db.scalars(sa.select(User).order_by(User.created_at.desc())).all()
    return templates.TemplateResponse(
        request=request,
        name="accounts.html",
        context={
            "user": user,
            "csrf_token": issue_csrf_token(request),
            "users": users,
            "error": error,
        },
    )


@app.get("/", include_in_schema=False)
def index(request: Request, db: Annotated[Session, Depends(get_db)]):
    user = get_optional_user(request, db)
    if user:
        return RedirectResponse("/dashboard/", status_code=303)
    return render_guest_storefront(request)


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request, db: Annotated[Session, Depends(get_db)]):
    user = get_optional_user(request, db)
    if user:
        return RedirectResponse("/dashboard/", status_code=303)
    success = "Akun berhasil dibuat. Silakan login dengan akun baru." if request.query_params.get("registered") == "1" else None
    return render_login(request, success=success)


@app.post("/login", response_class=HTMLResponse, include_in_schema=False)
def login_form(
    request: Request,
    identity: Annotated[str, Form()],
    password: Annotated[str, Form()],
    csrf_token: Annotated[str, Form()],
    db: Annotated[Session, Depends(get_db)],
):
    verify_csrf(request, csrf_token)
    user = find_account(db, identity)
    if user is None or not user.is_active or not user.check_password(password):
        return render_login(request, "Email/NIM atau kata sandi tidak valid.", 401)
    establish_session(request, user)
    return RedirectResponse(ROLE_PATHS[Role(user.role)], status_code=303)


@app.get("/register", response_class=HTMLResponse, include_in_schema=False)
def registration_page(request: Request, db: Annotated[Session, Depends(get_db)]):
    if get_optional_user(request, db):
        return RedirectResponse("/dashboard/", status_code=303)
    return render_registration(request)


@app.post("/register", response_class=HTMLResponse, include_in_schema=False)
def registration_form(
    request: Request,
    name: Annotated[str, Form()],
    identity: Annotated[str, Form()],
    role: Annotated[str, Form()],
    password: Annotated[str, Form()],
    password_confirm: Annotated[str, Form()],
    csrf_token: Annotated[str, Form()],
    db: Annotated[Session, Depends(get_db)],
):
    if get_optional_user(request, db):
        return RedirectResponse("/dashboard/", status_code=303)
    verify_csrf(request, csrf_token)
    form_data = {"name": name, "identity": identity, "role": role}
    if password != password_confirm:
        return render_registration(request, "Kata sandi tidak sama.", 400, form_data)
    try:
        registration = RegistrationRequest(
            name=name,
            identity=identity,
            role=role,
            password=password,
        )
        account = create_account(
            db,
            AccountCreate(
                name=registration.name,
                identity=registration.identity,
                role=Role(registration.role),
                password=registration.password,
            ),
        )
    except HTTPException as exc:
        db.rollback()
        return render_registration(request, str(exc.detail), exc.status_code, form_data)
    except ValueError:
        db.rollback()
        return render_registration(
            request,
            "Periksa kembali nama, email atau NIM, pilihan role, dan kata sandi (minimal 10 karakter).",
            422,
            form_data,
        )
    return RedirectResponse("/login?registered=1", status_code=303)


@app.post("/logout", include_in_schema=False)
def logout_form(request: Request, csrf_token: Annotated[str, Form()]):
    verify_csrf(request, csrf_token)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/dashboard/", include_in_schema=False)
def dashboard_home(request: Request, db: Annotated[Session, Depends(get_db)]):
    user = get_optional_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse(ROLE_PATHS[Role(user.role)], status_code=303)


def role_dashboard(expected_role: Role):
    def endpoint(request: Request, db: Annotated[Session, Depends(get_db)]):
        user = get_optional_user(request, db)
        if user is None:
            return RedirectResponse("/login", status_code=303)
        if user.role != expected_role.value:
            return RedirectResponse("/dashboard/", status_code=303)
        tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == user.id))
        return render_dashboard(request, user, tenant)

    return endpoint


app.add_api_route("/mahasiswa/", role_dashboard(Role.MAHASISWA), methods=["GET"], include_in_schema=False)
app.add_api_route("/dosen/", role_dashboard(Role.DOSEN), methods=["GET"], include_in_schema=False)
app.add_api_route("/penjual/", role_dashboard(Role.PENJUAL), methods=["GET"], include_in_schema=False)
app.add_api_route("/admin-panel/", role_dashboard(Role.ADMIN), methods=["GET"], include_in_schema=False)


@app.get("/admin/accounts/", response_class=HTMLResponse, include_in_schema=False)
def manage_accounts_page(request: Request, db: Annotated[Session, Depends(get_db)]):
    user = get_optional_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user.role != Role.ADMIN.value:
        return RedirectResponse("/dashboard/", status_code=303)
    return admin_accounts_context(request, db, user)


@app.post("/admin/accounts/", response_class=HTMLResponse, include_in_schema=False)
def create_account_form(
    request: Request,
    name: Annotated[str, Form()],
    identity: Annotated[str, Form()],
    role: Annotated[str, Form()],
    password: Annotated[str, Form()],
    password_confirm: Annotated[str, Form()],
    csrf_token: Annotated[str, Form()],
    db: Annotated[Session, Depends(get_db)],
    tenant_name: Annotated[str, Form()] = "",
    tenant_location: Annotated[str, Form()] = "",
):
    user = get_optional_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user.role != Role.ADMIN.value:
        return RedirectResponse("/dashboard/", status_code=303)
    verify_csrf(request, csrf_token)
    try:
        if password != password_confirm:
            raise HTTPException(status_code=422, detail="Kata sandi tidak sama.")
        if role not in (Role.MAHASISWA.value, Role.DOSEN.value, Role.PENJUAL.value):
            raise HTTPException(status_code=422, detail="Role akun tidak valid.")
        account = AccountCreate(
            name=name,
            identity=identity,
            role=Role(role),
            password=password,
            tenant_name=tenant_name,
            tenant_location=tenant_location,
        )
        create_account(db, account)
    except (HTTPException, ValueError) as exc:
        db.rollback()
        detail = exc.detail if isinstance(exc, HTTPException) else "Data akun tidak valid."
        return admin_accounts_context(request, db, user, str(detail))
    return RedirectResponse("/admin/accounts/", status_code=303)


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]):
    db.execute(sa.text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@app.post("/api/auth/login", response_model=UserResponse, tags=["authentication"])
def api_login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    user = find_account(db, payload.identity)
    if user is None or not user.is_active or not user.check_password(payload.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email/NIM atau kata sandi tidak valid.")
    csrf_token = establish_session(request, user)
    response = JSONResponse(content=UserResponse.model_validate(user).model_dump(mode="json"))
    response.headers["X-CSRF-Token"] = csrf_token
    return response


@app.post(
    "/api/auth/register",
    response_model=UserResponse,
    status_code=201,
    tags=["authentication"],
)
def api_register(
    payload: RegistrationRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    if get_optional_user(request, db):
        raise HTTPException(status_code=400, detail="Keluar sebelum mendaftarkan akun baru.")
    try:
        user = create_account(
            db,
            AccountCreate(
                name=payload.name,
                identity=payload.identity,
                role=Role(payload.role),
                password=payload.password,
            ),
        )
    except HTTPException:
        db.rollback()
        raise
    return JSONResponse(
        content=UserResponse.model_validate(user).model_dump(mode="json"),
        status_code=status.HTTP_201_CREATED,
    )


@app.post("/api/auth/logout", tags=["authentication"])
def api_logout(
    request: Request,
    csrf_token: Annotated[str, Form()],
):
    verify_csrf(request, csrf_token)
    request.session.clear()
    return {"status": "logged_out"}


@app.get("/api/auth/me", response_model=UserResponse, tags=["authentication"])
def api_me(user: Annotated[User, Depends(get_current_user)]):
    return user


@app.get("/api/menu", response_model=list[MenuResponse], tags=["menu"])
def list_menu(db: Annotated[Session, Depends(get_db)]):
    menus = db.scalars(
        sa.select(Menu)
        .options(joinedload(Menu.tenant), joinedload(Menu.category))
        .where(Menu.is_available.is_(True))
        .order_by(Menu.id)
    ).all()
    return [
        MenuResponse(
            id=menu.id,
            name=menu.name,
            price=menu.price,
            category=menu.category.name if menu.category else None,
            tenant=menu.tenant.name,
            location=menu.tenant.location,
            is_available=menu.is_available,
        )
        for menu in menus
    ]


def order_payload(order: Order) -> dict:
    return {
        "db_id": order.id,
        "id": order.order_number,
        "customer": order.customer.name if order.customer else order.guest_name,
        "shop": order.tenant.name,
        "items": order.items,
        "total": order.total,
        "status": order.status,
        "queue_number": f"{order.queue_number:03d}",
        "queue_date": order.queue_date.isoformat(),
        "service_mode": order.service_mode,
        "pickup": order.pickup_time,
        "payment": order.payment_method,
        "created_at": order.created_at.isoformat(),
    }


def next_queue_number(db: Session, tenant_id: int, queue_date: date) -> int:
    if db.get_bind().dialect.name != "sqlite":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Nomor antrean harian per kios saat ini memerlukan database SQLite.",
        )
    statement = (
        sqlite_insert(TenantQueueCounter)
        .values(tenant_id=tenant_id, queue_date=queue_date, last_number=1)
        .on_conflict_do_update(
            index_elements=["tenant_id", "queue_date"],
            set_={"last_number": TenantQueueCounter.last_number + 1},
        )
    )
    db.execute(statement)
    queue_number = db.scalar(
        sa.select(TenantQueueCounter.last_number).where(
            TenantQueueCounter.tenant_id == tenant_id,
            TenantQueueCounter.queue_date == queue_date,
        )
    )
    if queue_number is None:
        raise RuntimeError("Nomor antrean tidak berhasil dibuat.")
    return queue_number


@app.get("/api/orders", tags=["orders"])
def list_orders(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    query = sa.select(Order).options(joinedload(Order.customer), joinedload(Order.tenant))
    if user.role in (Role.MAHASISWA.value, Role.DOSEN.value):
        query = query.where(Order.customer_id == user.id)
    elif user.role == Role.PENJUAL.value:
        tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == user.id))
        if tenant is None:
            return []
        query = query.where(Order.tenant_id == tenant.id)
    elif user.role != Role.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akses pesanan ditolak.")
    ordering = (Order.created_at.desc(), Order.id.desc())
    if user.role == Role.PENJUAL.value:
        ordering = (Order.queue_date.desc(), Order.queue_number.asc(), Order.id.asc())
    orders = db.scalars(query.order_by(*ordering)).unique().all()
    return [order_payload(order) for order in orders]


def build_orders(
    payload: OrderCreate,
    db: Session,
    *,
    customer: User | None = None,
    guest_name: str | None = None,
    guest_session_id: str | None = None,
) -> list[Order]:
    quantities: dict[int, int] = {}
    for item in payload.items:
        quantities[item.menu_id] = quantities.get(item.menu_id, 0) + item.quantity
        if quantities[item.menu_id] > 50:
            raise HTTPException(status_code=422, detail="Jumlah tiap menu maksimal 50.")
    menus = db.scalars(
        sa.select(Menu)
        .options(joinedload(Menu.tenant))
        .where(Menu.id.in_(quantities))
    ).unique().all()
    menu_by_id = {menu.id: menu for menu in menus}
    if len(menu_by_id) != len(quantities):
        raise HTTPException(status_code=422, detail="Salah satu menu tidak ditemukan.")
    if any(not menu.is_available or not menu.tenant.is_open for menu in menus):
        raise HTTPException(status_code=409, detail="Menu tidak tersedia atau kios sedang tutup.")

    grouped: dict[int, list[Menu]] = {}
    for menu in menus:
        grouped.setdefault(menu.tenant_id, []).append(menu)

    queue_date = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    created_orders = []
    for tenant_id, tenant_menus in grouped.items():
        items = [
            {
                "name": menu.name,
                "quantity": quantities[menu.id],
                "unit_price": int(menu.price),
            }
            for menu in tenant_menus
        ]
        total = sum(item["quantity"] * item["unit_price"] for item in items)
        queue_number = next_queue_number(db, tenant_id, queue_date)
        order = Order(
            order_number=f"KS-{secrets.token_hex(4).upper()}",
            customer_id=customer.id if customer else None,
            tenant_id=tenant_id,
            items=items,
            total=total,
            pickup_time=(
                "Segera"
                if payload.service_mode == "Makan di tempat"
                else payload.pickup_time
            ),
            service_mode=payload.service_mode,
            payment_method=payload.payment_method,
            guest_name=guest_name,
            guest_session_id=guest_session_id,
            queue_date=queue_date,
            queue_number=queue_number,
        )
        db.add(order)
        db.flush()
        if customer:
            db.add(
                Notification(
                    user_id=customer.id,
                    order_id=order.id,
                    title="Pesanan berhasil dibuat",
                    message=f"Antrean {order.queue_number:03d} ({order.order_number}) sudah dikirim ke {order.tenant.name}.",
                )
            )
        db.add(
            Notification(
                user_id=order.tenant.user_id,
                order_id=order.id,
                title="Pesanan baru",
                message=f"Antrean {order.queue_number:03d} ({order.order_number}) dari {customer.name if customer else guest_name}.",
            )
        )
        created_orders.append(order)
    db.commit()
    for order in created_orders:
        db.refresh(order)
    return created_orders


@app.post("/api/orders", status_code=201, tags=["orders"])
def create_order(
    payload: OrderCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    verify_csrf(request, request.headers.get("X-CSRF-Token"))
    if user.role not in (Role.MAHASISWA.value, Role.DOSEN.value):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hanya mahasiswa dan dosen yang dapat memesan.")

    created_orders = build_orders(payload, db, customer=user)
    return [order_payload(order) for order in created_orders]


@app.get("/api/guest/orders", tags=["orders"])
def list_guest_orders(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    guest_session_id = request.session.get("guest_session_id")
    if not guest_session_id:
        return []
    orders = db.scalars(
        sa.select(Order)
        .options(joinedload(Order.customer), joinedload(Order.tenant))
        .where(Order.guest_session_id == guest_session_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    ).unique().all()
    return [order_payload(order) for order in orders]


@app.post("/api/guest/orders", status_code=201, tags=["orders"])
def create_guest_order(
    payload: GuestOrderCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    verify_csrf(request, request.headers.get("X-CSRF-Token"))
    guest_session_id = request.session.setdefault(
        "guest_session_id", secrets.token_urlsafe(32)
    )
    guest_name = payload.customer_name.strip()
    if not guest_name:
        raise HTTPException(status_code=422, detail="Nama pemesan wajib diisi.")
    created_orders = build_orders(
        payload,
        db,
        guest_name=guest_name,
        guest_session_id=guest_session_id,
    )
    return [order_payload(order) for order in created_orders]


@app.patch("/api/orders/{order_id}/status", tags=["orders"])
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    verify_csrf(request, request.headers.get("X-CSRF-Token"))
    if user.role != Role.PENJUAL.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hanya penjual yang dapat mengubah status.")
    tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == user.id))
    order = db.scalar(
        sa.select(Order)
        .options(joinedload(Order.customer), joinedload(Order.tenant))
        .where(Order.id == order_id)
    )
    if order is None or tenant is None or order.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pesanan tidak ditemukan.")
    allowed = {
        "Menunggu konfirmasi": {"Sedang diproses", "Ditolak"},
        "Sedang diproses": {"Siap diambil"},
        "Siap diambil": {"Selesai"},
        "Selesai": set(),
        "Ditolak": set(),
    }
    if payload.status not in allowed[order.status]:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Perubahan status pesanan tidak valid.")
    order.status = payload.status
    title = "Pesanan ditolak" if payload.status == "Ditolak" else f"Pesanan {payload.status.lower()}"
    if order.customer_id is not None:
        db.add(
            Notification(
                user_id=order.customer_id,
                order_id=order.id,
                title=title,
                message=f"Pesanan {order.order_number} di {order.tenant.name} {payload.status.lower()}.",
            )
        )
    db.commit()
    db.refresh(order)
    return order_payload(order)


@app.get("/api/notifications", tags=["notifications"])
def list_notifications(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    notifications = db.scalars(
        sa.select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    ).all()
    return [
        {
            "id": notification.id,
            "title": notification.title,
            "message": notification.message,
            "is_read": notification.is_read,
            "created_at": notification.created_at.isoformat(),
        }
        for notification in notifications
    ]


@app.patch("/api/notifications/read", tags=["notifications"])
def mark_notifications_read(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    verify_csrf(request, request.headers.get("X-CSRF-Token"))
    notifications = db.scalars(
        sa.select(Notification).where(
            Notification.user_id == user.id,
            Notification.is_read.is_(False),
        )
    ).all()
    for notification in notifications:
        notification.is_read = True
    db.commit()
    return {"updated": len(notifications)}


@app.get("/api/admin/accounts", response_model=list[UserResponse], tags=["admin"])
def api_list_accounts(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_admin)],
):
    return db.scalars(sa.select(User).order_by(User.created_at.desc())).all()


@app.post("/api/admin/accounts", response_model=UserResponse, status_code=201, tags=["admin"])
def api_create_account(
    payload: AccountCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_admin)],
):
    try:
        return create_account(db, payload)
    except HTTPException:
        db.rollback()
        raise

