from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import base64
import hmac
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Annotated

import sqlalchemy as sa
from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload, selectinload
from starlette.middleware.sessions import SessionMiddleware

from .database import SessionLocal, create_tables, engine, get_db
from .models import (
    ACTIVE_STATUSES,
    PAYMENT_METHOD,
    PAYMENT_PAID,
    PAYMENT_UNPAID,
    SLOT_RELEASED_STATUSES,
    STATUS_DIBATALKAN,
    STATUS_DIPROSES,
    STATUS_DITOLAK,
    STATUS_MENUNGGU,
    STATUS_SELESAI,
    STATUS_SIAP,
    STATUS_TIDAK_DIAMBIL,
    Category,
    Menu,
    Notification,
    Order,
    OrderStatusHistory,
    Tenant,
    User,
)
from .schemas import (
    MENU_CATEGORIES,
    AccountCreate,
    AccountUpdate,
    LoginRequest,
    MenuCreate,
    MenuPhotoUpload,
    MenuResponse,
    MenuUpdate,
    OrderCancel,
    OrderCreate,
    OrderStatusUpdate,
    PaymentUpdate,
    QrisUpload,
    Role,
    TenantUpdate,
    UserResponse,
)

logger = logging.getLogger("kantinskuy")

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
STATIC_DIR = PROJECT_DIR / "app" / "static"
templates = Jinja2Templates(directory=str(BACKEND_DIR / "app" / "templates"))
ROLE_PATHS = {
    Role.PENJUAL: "/penjual/",
    Role.ADMIN: "/admin-panel/",
}
ROLE_LABELS = {
    Role.PENJUAL: "Penjual",
    Role.ADMIN: "Admin",
}

# Indonesia (WIB) tidak memakai DST, sehingga offset tetap UTC+7 cukup dan tidak butuh paket tzdata.
WIB = timezone(timedelta(hours=7))
SLOT_MINUTES = 15
# Jam pengambilan pesanan (WIB). Dapat diubah lewat .env, mis. SLOT_OPEN_HOUR=0 dan SLOT_CLOSE_HOUR=24
# agar demo/presentasi di luar jam kantin tetap bisa memesan.
SLOT_OPEN_HOUR = max(0, min(int(os.getenv("SLOT_OPEN_HOUR", "7")), 23))
SLOT_CLOSE_HOUR = max(SLOT_OPEN_HOUR + 1, min(int(os.getenv("SLOT_CLOSE_HOUR", "17")), 24))
THROTTLE_MESSAGE = "Terlalu banyak percobaan masuk. Coba lagi dalam beberapa menit."


def now_wib() -> datetime:
    return datetime.now(WIB)


def iso_utc(value: datetime | None) -> str | None:
    """Kolom waktu disimpan sebagai UTC tanpa tzinfo; kirim ke klien dengan penanda 'Z'."""
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


class LoginThrottle:
    """Pembatas percobaan login gagal (NFR01 keamanan), disimpan di memori proses."""

    def __init__(self, limit: int = 5, window_seconds: int = 600) -> None:
        self.limit = limit
        self.window = window_seconds
        self.failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.window
        recent = [stamp for stamp in self.failures.get(key, []) if stamp > cutoff]
        if recent:
            self.failures[key] = recent
        else:
            self.failures.pop(key, None)
        return recent

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.limit

    def fail(self, key: str) -> None:
        self.failures.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self.failures.clear()
        else:
            self.failures.pop(key, None)


login_throttle = LoginThrottle(limit=int(os.getenv("LOGIN_MAX_ATTEMPTS", "5")))
# Pelanggan tanpa akun: batasi pesanan per alamat IP (longgar karena banyak mahasiswa memakai Wi-Fi kampus yang sama)
# dan jumlah pesanan berjalan per perangkat agar pesanan iseng tidak menumpuk di slot kios.
order_throttle = LoginThrottle(limit=int(os.getenv("ORDER_MAX_PER_10_MIN", "60")))
MAX_ACTIVE_ORDERS_PER_DEVICE = int(os.getenv("MAX_ACTIVE_ORDERS_PER_DEVICE", "3"))
DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def throttle_key(request: Request, identity: str) -> str:
    host = request.client.host if request.client else "-"
    return f"{host}|{identity.strip().lower()}"


DEMO_SELLERS = (
    (
        "Warung Bu Sari", "busari@kantinskuy.local", "Kantin Utama · Blok A-2", 10,
        [
            ("Nasi Ayam Geprek", 15000, "Makanan Berat", "Ayam crispy, sambal bawang, lalapan", True),
            ("Nasi Rames", 13000, "Makanan Berat", "Nasi, telur balado, orek tempe", True),
            ("Soto Ayam", 14000, "Makanan Berat", "Kuah kuning, suwiran ayam, telur", False),
            ("Es Jeruk", 5000, "Minuman", "Jeruk peras segar", True),
            ("Es Teh Manis", 4000, "Minuman", None, True),
        ],
    ),
    (
        "Mie Ayam Pak Joko", "pakjoko@kantinskuy.local", "Kantin Utama · Blok B-1", 12,
        [
            ("Mie Ayam Bakso", 16000, "Makanan Berat", "Mie ayam dengan bakso sapi", True),
            ("Mie Ayam Biasa", 13000, "Makanan Berat", None, True),
            ("Pangsit Goreng", 6000, "Makanan Ringan", "5 potong", True),
            ("Es Teh Manis", 3500, "Minuman", None, True),
        ],
    ),
    (
        "Kedai Kopi Aren", "kopiaren@kantinskuy.local", "Kantin Utama · Blok C-1", 8,
        [
            ("Kopi Susu Gula Aren", 14000, "Minuman", None, True),
            ("Es Teh Tarik", 8000, "Minuman", None, True),
            ("Es Teh Manis", 4500, "Minuman", None, True),
            ("Roti Bakar Cokelat", 10000, "Makanan Ringan", None, True),
        ],
    ),
)


def seed_demo_data() -> None:
    admin_email = os.getenv("ADMIN_EMAIL", "admin@kantinskuy.local").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD")
    if not admin_password:
        logger.warning("ADMIN_PASSWORD belum diatur; memakai kata sandi bawaan. Ubah sebelum pilot.")
        admin_password = "admin12345"
    seed_demo = os.getenv("SEED_DEMO_DATA", "1").strip().lower() not in {"0", "false", "no"}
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
        for name in MENU_CATEGORIES:
            category = db.scalar(sa.select(Category).where(Category.name == name))
            if category is None:
                category = Category(name=name)
                db.add(category)
            categories[name] = category
        db.flush()

        if not seed_demo:
            db.commit()
            return

        for tenant_name, email, location, prep, items in DEMO_SELLERS:
            seller = db.scalar(sa.select(User).where(User.email == email))
            if seller is None:
                seller = User(name=tenant_name, email=email, role=Role.PENJUAL.value)
                seller.set_password("penjual123")
                seller.tenant = Tenant(
                    name=tenant_name, location=location, is_open=True, prep_minutes=prep
                )
                db.add(seller)
                db.flush()
            tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == seller.id))
            if tenant is None:
                tenant = Tenant(
                    user_id=seller.id, name=tenant_name, location=location, is_open=True,
                    prep_minutes=prep,
                )
                db.add(tenant)
                db.flush()
            existing_menu_names = set(
                db.scalars(sa.select(Menu.name).where(Menu.tenant_id == tenant.id)).all()
            )
            for name, price, category_name, description, available in items:
                if name not in existing_menu_names:
                    db.add(
                        Menu(
                            tenant_id=tenant.id,
                            name=name,
                            price=price,
                            description=description,
                            category=categories[category_name],
                            is_available=available,
                        )
                    )

        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    seed_demo_data()
    yield


def _session_secret() -> str:
    secret = os.getenv("SECRET_KEY")
    if secret:
        return secret
    logger.warning(
        "SECRET_KEY belum diatur; memakai kunci acak sementara (sesi login hilang saat server restart)."
    )
    return secrets.token_urlsafe(32)


app = FastAPI(
    title="KantinSkuy API",
    description="API KantinSkuy: pre-order kantin kampus dengan pengambilan mandiri.",
    version="1.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    SessionMiddleware,
    secret_key=_session_secret(),
    same_site="lax",
    https_only=os.getenv("HTTPS_ONLY", "0").strip().lower() in {"1", "true", "yes"},
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(
        STATIC_DIR / "kantin" / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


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


def csrf_protect(request: Request) -> None:
    # Pengguna yang belum login mendapat 401 (bukan 403 CSRF).
    if request.session.get("user_id") is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Silakan login terlebih dahulu.")
    verify_csrf(request, request.headers.get("X-CSRF-Token"))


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


def require_seller(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Tenant:
    if user.role != Role.PENJUAL.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akses penjual diperlukan.")
    tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == user.id))
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profil kios belum dibuat admin.")
    return tenant


def account_payload(user: User) -> dict[str, str | int | bool | None]:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "nim": user.nim,
        "role": user.role,
        "is_active": user.is_active,
        "tenant_name": user.tenant.name if user.tenant else None,
        "tenant_location": user.tenant.location if user.tenant else None,
        "tenant_is_open": user.tenant.is_open if user.tenant else None,
        "created_at": iso_utc(user.created_at),
    }


def create_account(db: Session, payload: AccountCreate) -> User:
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Nama wajib diisi.")
    identity = payload.identity.strip()
    if not identity:
        raise HTTPException(status_code=422, detail="Email atau NIM wajib diisi.")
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
            status_code=422,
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


def render_dashboard(request: Request, user: User, tenant: Tenant | None):
    ui_role = {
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
        "user_id": user.id,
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


def render_customer_page(request: Request):
    """Halaman pelanggan: tanpa login. Pesanan dikenali lewat ID perangkat di browser."""
    context = {
        "role": "customer",
        "role_label": "Pelanggan",
        "accounts_url": "",
        "user_id": None,
    }
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"user": None, "csrf_token": "", "dashboard_context": context},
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


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request):
    return render_customer_page(request)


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
    key = throttle_key(request, identity)
    if login_throttle.blocked(key):
        return render_login(request, THROTTLE_MESSAGE, 429)
    user = find_account(db, identity)
    if user is None or not user.is_active or not user.check_password(password):
        login_throttle.fail(key)
        return render_login(request, "Email/NIM atau kata sandi tidak valid.", 401)
    login_throttle.reset(key)
    establish_session(request, user)
    return RedirectResponse(ROLE_PATHS[Role(user.role)], status_code=303)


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
        if role != Role.PENJUAL.value:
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
    key = throttle_key(request, payload.identity)
    if login_throttle.blocked(key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=THROTTLE_MESSAGE)
    user = find_account(db, payload.identity)
    if user is None or not user.is_active or not user.check_password(payload.password):
        login_throttle.fail(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email/NIM atau kata sandi tidak valid.")
    login_throttle.reset(key)
    csrf_token = establish_session(request, user)
    response = JSONResponse(content=UserResponse.model_validate(user).model_dump(mode="json"))
    response.headers["X-CSRF-Token"] = csrf_token
    return response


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


# ---------------------------------------------------------------- katalog (FR02, FR03)


def active_tenant_filter():
    return sa.and_(User.is_active.is_(True), User.role == Role.PENJUAL.value)


def tenant_photo_url(tenant: Tenant) -> str | None:
    return f"/api/tenants/{tenant.id}/photo?v={tenant.photo}" if tenant.photo else None


@app.get("/api/tenants", tags=["menu"])
def list_tenants(db: Annotated[Session, Depends(get_db)]):
    tenants = db.scalars(
        sa.select(Tenant)
        .join(User, Tenant.user_id == User.id)
        .options(selectinload(Tenant.menus))
        .where(active_tenant_filter())
        .order_by(Tenant.name)
    ).all()
    return [
        {
            "id": tenant.id,
            "name": tenant.name,
            "location": tenant.location,
            "is_open": tenant.is_open,
            "prep_minutes": tenant.prep_minutes,
            "has_qris": bool(tenant.qris_image),
            "photo_url": tenant_photo_url(tenant),
            "menu_count": len(tenant.menus),
            "available_count": sum(1 for menu in tenant.menus if menu.is_available),
        }
        for tenant in tenants
    ]


@app.get("/api/menu", response_model=list[MenuResponse], tags=["menu"])
def list_menu(db: Annotated[Session, Depends(get_db)], tenant_id: int | None = None):
    query = (
        sa.select(Menu)
        .join(Tenant, Menu.tenant_id == Tenant.id)
        .join(User, Tenant.user_id == User.id)
        .options(joinedload(Menu.tenant), joinedload(Menu.category))
        .where(active_tenant_filter())
        .order_by(Tenant.name, Menu.is_available.desc(), Menu.name)
    )
    if tenant_id is not None:
        query = query.where(Menu.tenant_id == tenant_id)
    menus = db.scalars(query).unique().all()
    return [menu_response(menu) for menu in menus]


def menu_response(menu: Menu) -> MenuResponse:
    return MenuResponse(
        id=menu.id,
        name=menu.name,
        price=menu.price,
        category=menu.category.name if menu.category else None,
        description=menu.description,
        tenant_id=menu.tenant_id,
        tenant=menu.tenant.name,
        location=menu.tenant.location,
        tenant_is_open=menu.tenant.is_open,
        is_available=menu.is_available,
        photo_url=f"/api/menu/{menu.id}/photo?v={menu.photo}" if menu.photo else None,
    )


@app.get("/api/menu/{menu_id}/photo", tags=["menu"])
def menu_photo(menu_id: int, db: Annotated[Session, Depends(get_db)]):
    """Foto menu (publik). Gambar disimpan di database, bukan di folder upload."""
    menu = db.get(Menu, menu_id)
    if menu is None or not menu.photo or not menu.photo_data:
        raise HTTPException(status_code=404, detail="Foto menu belum tersedia.")
    header, _, data = menu.photo_data.partition(",")
    media_type = header.removeprefix("data:").split(";")[0]
    return Response(
        content=base64.b64decode(data),
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


# ---------------------------------------------------------------- slot pickup (FR03/F-05)


def slot_label(start: datetime) -> str:
    end = start + timedelta(minutes=SLOT_MINUTES)
    return f"{start:%H.%M}–{end:%H.%M}"


def build_slots(db: Session, tenant: Tenant, include_past: bool = False) -> list[dict]:
    now = now_wib()
    today = now.strftime("%Y-%m-%d")
    usage = dict(
        db.execute(
            sa.select(Order.pickup_time, sa.func.count(Order.id))
            .where(
                Order.tenant_id == tenant.id,
                Order.pickup_date == today,
                Order.status.not_in(SLOT_RELEASED_STATUSES),
            )
            .group_by(Order.pickup_time)
        ).all()
    )
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = day_start + timedelta(hours=SLOT_OPEN_HOUR)
    close = day_start + timedelta(hours=SLOT_CLOSE_HOUR)
    slots = []
    while start < close:
        end = start + timedelta(minutes=SLOT_MINUTES)
        # Slot hanya dapat dipesan bila waktu tersisa sampai akhir slot cukup untuk menyiapkan pesanan.
        upcoming = (end - now) >= timedelta(minutes=tenant.prep_minutes)
        used = int(usage.get(slot_label(start), 0))
        remaining = max(tenant.slot_capacity - used, 0)
        if include_past or upcoming:
            slots.append(
                {
                    "label": slot_label(start),
                    "start": f"{start:%H:%M}",
                    "end": f"{end:%H:%M}",
                    "used": used,
                    "capacity": tenant.slot_capacity,
                    "remaining": remaining,
                    "past": not upcoming,
                    "available": upcoming and remaining > 0,
                }
            )
        start = end
    return slots


@app.get("/api/tenants/{tenant_id}/slots", tags=["menu"])
def list_tenant_slots(tenant_id: int, db: Annotated[Session, Depends(get_db)]):
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Kios tidak ditemukan.")
    return build_slots(db, tenant)


# ---------------------------------------------------------------- pesanan (FR03-FR05, FR07)


def order_payload(order: Order) -> dict:
    return {
        "db_id": order.id,
        "id": order.order_number,
        "customer": order.customer_name,
        "customer_phone": order.customer_phone,
        "shop": order.tenant.name,
        "shop_location": order.tenant.location,
        "prep_minutes": order.tenant.prep_minutes,
        "items": order.items,
        "total": order.total,
        "status": order.status,
        "pickup": order.pickup_time,
        "pickup_date": order.pickup_date,
        "payment": order.payment_method,
        "qris": bool(order.tenant.qris_image),
        "tenant_id": order.tenant_id,
        "payment_status": order.payment_status,
        "note": order.note,
        "reason": order.reason,
        "created_at": iso_utc(order.created_at),
        "updated_at": iso_utc(order.updated_at),
        "history": [
            {"status": entry.status, "at": iso_utc(entry.created_at)} for entry in order.history
        ],
    }


ORDER_LOAD_OPTIONS = (
    joinedload(Order.tenant),
    selectinload(Order.history),
)


def record_status(order: Order, new_status: str) -> None:
    order.status = new_status
    order.history.append(OrderStatusHistory(status=new_status))


def require_device_id(request: Request) -> str:
    device_id = request.headers.get("X-Device-Id", "")
    if not DEVICE_ID_PATTERN.fullmatch(device_id):
        raise HTTPException(status_code=400, detail="Identitas perangkat tidak valid. Muat ulang halaman.")
    return device_id


@app.get("/api/orders", tags=["orders"])
def list_orders(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: int = 200,
):
    """Daftar pesanan untuk penjual (kiosnya) dan admin (semua kios)."""
    limit = max(1, min(limit, 500))
    query = sa.select(Order).options(*ORDER_LOAD_OPTIONS)
    if user.role == Role.PENJUAL.value:
        tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == user.id))
        if tenant is None:
            return []
        query = query.where(Order.tenant_id == tenant.id)
    elif user.role != Role.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akses pesanan ditolak.")
    orders = db.scalars(query.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit)).unique().all()
    return [order_payload(order) for order in orders]


@app.get("/api/my/orders", tags=["orders"])
def my_orders(
    db: Annotated[Session, Depends(get_db)],
    device_id: Annotated[str, Depends(require_device_id)],
):
    """Pesanan milik perangkat ini (pelanggan tanpa akun)."""
    orders = db.scalars(
        sa.select(Order)
        .options(*ORDER_LOAD_OPTIONS)
        .where(Order.device_id == device_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(100)
    ).unique().all()
    return [order_payload(order) for order in orders]


@app.post("/api/orders", status_code=201, tags=["orders"])
def create_order(
    payload: OrderCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    device_id: Annotated[str, Depends(require_device_id)],
):
    client_ip = request.client.host if request.client else "-"
    if order_throttle.blocked(client_ip):
        raise HTTPException(status_code=429, detail="Terlalu banyak pesanan dalam waktu singkat. Coba lagi sebentar lagi.")
    active_orders = int(
        db.scalar(
            sa.select(sa.func.count(Order.id)).where(
                Order.device_id == device_id, Order.status.in_(ACTIVE_STATUSES)
            )
        )
        or 0
    )
    if active_orders >= MAX_ACTIVE_ORDERS_PER_DEVICE:
        raise HTTPException(
            status_code=409,
            detail=f"Kamu masih punya {active_orders} pesanan berjalan. Selesaikan atau batalkan dulu sebelum memesan lagi.",
        )

    quantities: dict[int, int] = {}
    for item in payload.items:
        quantities[item.menu_id] = quantities.get(item.menu_id, 0) + item.quantity
        if quantities[item.menu_id] > 50:
            raise HTTPException(status_code=422, detail="Jumlah tiap menu maksimal 50.")
    menus = db.scalars(
        sa.select(Menu)
        .options(joinedload(Menu.tenant).joinedload(Tenant.user))
        .where(Menu.id.in_(quantities))
    ).unique().all()
    menu_by_id = {menu.id: menu for menu in menus}
    if len(menu_by_id) != len(quantities):
        raise HTTPException(status_code=422, detail="Salah satu menu tidak ditemukan.")
    tenants = {menu.tenant_id: menu.tenant for menu in menus}
    if len(tenants) != 1:
        raise HTTPException(status_code=422, detail="Satu pesanan hanya boleh berisi menu dari satu kios.")
    tenant = next(iter(tenants.values()))
    if not tenant.user.is_active or not tenant.is_open:
        raise HTTPException(status_code=409, detail=f"{tenant.name} sedang tutup.")
    if payload.payment_method == "QRIS" and not tenant.qris_image:
        raise HTTPException(status_code=409, detail=f"{tenant.name} belum menyediakan QRIS. Pilih bayar Tunai.")
    unavailable = [menu.name for menu in menus if not menu.is_available]
    if unavailable:
        raise HTTPException(status_code=409, detail=f"Menu habis: {', '.join(unavailable)}.")

    slot = next((entry for entry in build_slots(db, tenant, include_past=True) if entry["label"] == payload.pickup_time), None)
    if slot is None:
        raise HTTPException(status_code=422, detail="Jam ambil tidak valid.")
    if slot["past"]:
        raise HTTPException(status_code=422, detail="Jam ambil sudah lewat atau terlalu dekat dengan waktu sekarang.")
    if slot["remaining"] <= 0:
        raise HTTPException(status_code=409, detail="Slot jam ambil sudah penuh. Pilih jam lain.")

    items = [
        {
            "name": menu.name,
            "quantity": quantities[menu.id],
            "unit_price": int(menu.price),
        }
        for menu in menus
    ]
    total = sum(item["quantity"] * item["unit_price"] for item in items)
    order = Order(
        order_number=f"TMP-{secrets.token_hex(6)}",
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        device_id=device_id,
        tenant_id=tenant.id,
        items=items,
        total=total,
        pickup_time=payload.pickup_time,
        pickup_date=now_wib().strftime("%Y-%m-%d"),
        payment_method=payload.payment_method,
        payment_status=PAYMENT_UNPAID,
        note=payload.note,
        status=STATUS_MENUNGGU,
    )
    order.history.append(OrderStatusHistory(status=STATUS_MENUNGGU))
    db.add(order)
    db.flush()
    order.order_number = f"KS-{order.id:04d}"
    db.add(
        Notification(
            user_id=tenant.user_id,
            order_id=order.id,
            title="Pesanan baru",
            message=f"Pesanan {order.order_number} dari {order.customer_name}, ambil {order.pickup_time}.",
        )
    )
    db.commit()
    order_throttle.fail(client_ip)  # mencatat satu pesanan dari IP ini
    created = db.scalar(sa.select(Order).options(*ORDER_LOAD_OPTIONS).where(Order.id == order.id))
    return order_payload(created)


STATUS_TRANSITIONS = {
    STATUS_MENUNGGU: {STATUS_DIPROSES, STATUS_DITOLAK},
    STATUS_DIPROSES: {STATUS_SIAP},
    STATUS_SIAP: {STATUS_SELESAI, STATUS_TIDAK_DIAMBIL},
}


def load_seller_order(db: Session, tenant: Tenant, order_id: int) -> Order:
    order = db.scalar(sa.select(Order).options(*ORDER_LOAD_OPTIONS).where(Order.id == order_id))
    if order is None or order.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pesanan tidak ditemukan.")
    return order


@app.patch("/api/orders/{order_id}/status", tags=["orders"], dependencies=[Depends(csrf_protect)])
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    order = load_seller_order(db, tenant, order_id)
    if payload.status not in STATUS_TRANSITIONS.get(order.status, set()):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Perubahan status pesanan tidak valid.")
    reason = (payload.reason or "").strip() or None
    record_status(order, payload.status)
    if payload.status == STATUS_DITOLAK:
        order.reason = reason
    if payload.status == STATUS_SELESAI:
        # Pembayaran dilakukan langsung di kantin saat pengambilan.
        order.payment_status = PAYMENT_PAID

    db.commit()
    db.refresh(order)
    return order_payload(order)


@app.patch("/api/orders/{order_id}/payment", tags=["orders"], dependencies=[Depends(csrf_protect)])
def update_order_payment(
    order_id: int,
    payload: PaymentUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    order = load_seller_order(db, tenant, order_id)
    if order.status in (STATUS_DITOLAK, STATUS_DIBATALKAN):
        raise HTTPException(status_code=409, detail="Pesanan ini sudah tidak aktif.")
    order.payment_status = payload.payment_status
    db.commit()
    db.refresh(order)
    return order_payload(order)


@app.post("/api/orders/{order_id}/cancel", tags=["orders"])
def cancel_order(
    order_id: int,
    payload: OrderCancel,
    db: Annotated[Session, Depends(get_db)],
    device_id: Annotated[str, Depends(require_device_id)],
):
    order = db.scalar(sa.select(Order).options(*ORDER_LOAD_OPTIONS).where(Order.id == order_id))
    if order is None or order.device_id != device_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pesanan tidak ditemukan.")
    if order.status != STATUS_MENUNGGU:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pesanan yang sudah diterima penjual tidak dapat dibatalkan. Hubungi kios.",
        )
    record_status(order, STATUS_DIBATALKAN)
    order.reason = (payload.reason or "").strip() or "Dibatalkan oleh pemesan"
    db.add(
        Notification(
            user_id=order.tenant.user_id,
            order_id=order.id,
            title="Pesanan dibatalkan",
            message=f"Pesanan {order.order_number} dibatalkan oleh {order.customer_name}.",
        )
    )
    db.commit()
    db.refresh(order)
    return order_payload(order)


# ---------------------------------------------------------------- notifikasi (FR05)


@app.get("/api/notifications", tags=["notifications"])
def list_notifications(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    notifications = db.scalars(
        sa.select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": notification.id,
            "order_id": notification.order_id,
            "title": notification.title,
            "message": notification.message,
            "is_read": notification.is_read,
            "created_at": iso_utc(notification.created_at),
        }
        for notification in notifications
    ]


@app.patch("/api/notifications/read", tags=["notifications"], dependencies=[Depends(csrf_protect)])
def mark_notifications_read(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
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


# ---------------------------------------------------------------- penjual (FR04, FR06)


def tenant_payload(tenant: Tenant) -> dict:
    return {
        "id": tenant.id,
        "name": tenant.name,
        "location": tenant.location,
        "is_open": tenant.is_open,
        "prep_minutes": tenant.prep_minutes,
        "slot_capacity": tenant.slot_capacity,
        "has_qris": bool(tenant.qris_image),
        "photo_url": tenant_photo_url(tenant),
    }


@app.get("/api/seller/tenant", tags=["seller"])
def seller_tenant(tenant: Annotated[Tenant, Depends(require_seller)]):
    return tenant_payload(tenant)


@app.patch("/api/seller/tenant", tags=["seller"], dependencies=[Depends(csrf_protect)])
def update_seller_tenant(
    payload: TenantUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    changes = payload.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(tenant, field, value)
    db.commit()
    db.refresh(tenant)
    return tenant_payload(tenant)


@app.get("/api/seller/slots", tags=["seller"])
def seller_slots(
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    return build_slots(db, tenant, include_past=True)


@app.get("/api/tenants/{tenant_id}/qris", tags=["menu"])
def tenant_qris(tenant_id: int, db: Annotated[Session, Depends(get_db)]):
    """Gambar QRIS milik kios (statis, tanpa payment gateway)."""
    tenant = db.get(Tenant, tenant_id)
    if tenant is None or not tenant.qris_image:
        raise HTTPException(status_code=404, detail="QRIS belum tersedia.")
    header, _, data = tenant.qris_image.partition(",")
    media_type = header.removeprefix("data:").split(";")[0]
    return Response(
        content=base64.b64decode(data),
        media_type=media_type,
        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
    )


@app.put("/api/seller/qris", tags=["seller"], dependencies=[Depends(csrf_protect)])
def upload_seller_qris(
    payload: QrisUpload,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    tenant.qris_image = payload.image
    db.commit()
    db.refresh(tenant)
    return tenant_payload(tenant)


@app.delete("/api/seller/qris", tags=["seller"], dependencies=[Depends(csrf_protect)])
def delete_seller_qris(
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    tenant.qris_image = None
    db.commit()
    db.refresh(tenant)
    return tenant_payload(tenant)


@app.get("/api/tenants/{tenant_id}/photo", tags=["menu"])
def tenant_photo(tenant_id: int, db: Annotated[Session, Depends(get_db)]):
    """Foto profil kios (publik). Gambar disimpan di database, bukan di folder upload."""
    tenant = db.get(Tenant, tenant_id)
    if tenant is None or not tenant.photo or not tenant.photo_data:
        raise HTTPException(status_code=404, detail="Foto kios belum tersedia.")
    header, _, data = tenant.photo_data.partition(",")
    media_type = header.removeprefix("data:").split(";")[0]
    return Response(
        content=base64.b64decode(data),
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


@app.put("/api/seller/photo", tags=["seller"], dependencies=[Depends(csrf_protect)])
def upload_seller_photo(
    payload: MenuPhotoUpload,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    tenant.photo_data = payload.image
    tenant.photo = str(int(time.time()))
    db.commit()
    db.refresh(tenant)
    return tenant_payload(tenant)


@app.delete("/api/seller/photo", tags=["seller"], dependencies=[Depends(csrf_protect)])
def delete_seller_photo(
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    tenant.photo_data = None
    tenant.photo = None
    db.commit()
    db.refresh(tenant)
    return tenant_payload(tenant)


def get_or_create_category(db: Session, name: str) -> Category:
    category = db.scalar(sa.select(Category).where(Category.name == name))
    if category is None:
        category = Category(name=name)
        db.add(category)
        db.flush()
    return category


def load_seller_menu(db: Session, tenant: Tenant, menu_id: int) -> Menu:
    menu = db.scalar(
        sa.select(Menu)
        .options(joinedload(Menu.tenant), joinedload(Menu.category))
        .where(Menu.id == menu_id)
        .execution_options(populate_existing=True)
    )
    if menu is None or menu.tenant_id != tenant.id:
        raise HTTPException(status_code=404, detail="Menu tidak ditemukan.")
    return menu


@app.get("/api/seller/menus", response_model=list[MenuResponse], tags=["seller"])
def seller_menus(
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    menus = db.scalars(
        sa.select(Menu)
        .options(joinedload(Menu.tenant), joinedload(Menu.category))
        .where(Menu.tenant_id == tenant.id)
        .order_by(Menu.name)
    ).unique().all()
    return [menu_response(menu) for menu in menus]


@app.post(
    "/api/seller/menus",
    response_model=MenuResponse,
    status_code=201,
    tags=["seller"],
    dependencies=[Depends(csrf_protect)],
)
def create_seller_menu(
    payload: MenuCreate,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    duplicate = db.scalar(
        sa.select(Menu.id).where(
            Menu.tenant_id == tenant.id, sa.func.lower(Menu.name) == payload.name.lower()
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="Menu dengan nama itu sudah ada di kiosmu.")
    menu = Menu(
        tenant_id=tenant.id,
        name=payload.name,
        price=payload.price,
        description=(payload.description or "").strip() or None,
        category=get_or_create_category(db, payload.category),
        is_available=True,
    )
    db.add(menu)
    db.commit()
    return menu_response(load_seller_menu(db, tenant, menu.id))


@app.patch(
    "/api/seller/menus/{menu_id}",
    response_model=MenuResponse,
    tags=["seller"],
    dependencies=[Depends(csrf_protect)],
)
def update_seller_menu(
    menu_id: int,
    payload: MenuUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    menu = load_seller_menu(db, tenant, menu_id)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is not None:
        name = changes["name"].strip()
        duplicate = db.scalar(
            sa.select(Menu.id).where(
                Menu.tenant_id == tenant.id,
                sa.func.lower(Menu.name) == name.lower(),
                Menu.id != menu.id,
            )
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="Menu dengan nama itu sudah ada di kiosmu.")
        menu.name = name
    if changes.get("price") is not None:
        menu.price = changes["price"]
    if changes.get("category") is not None:
        menu.category = get_or_create_category(db, changes["category"])
    if "description" in changes:
        menu.description = (changes["description"] or "").strip() or None
    if changes.get("is_available") is not None:
        menu.is_available = changes["is_available"]
    db.commit()
    return menu_response(load_seller_menu(db, tenant, menu.id))


@app.put(
    "/api/seller/menus/{menu_id}/photo",
    response_model=MenuResponse,
    tags=["seller"],
    dependencies=[Depends(csrf_protect)],
)
def upload_menu_photo(
    menu_id: int,
    payload: MenuPhotoUpload,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    menu = load_seller_menu(db, tenant, menu_id)
    menu.photo_data = payload.image
    menu.photo = str(int(time.time()))
    db.commit()
    return menu_response(load_seller_menu(db, tenant, menu.id))


@app.delete(
    "/api/seller/menus/{menu_id}/photo",
    response_model=MenuResponse,
    tags=["seller"],
    dependencies=[Depends(csrf_protect)],
)
def delete_menu_photo(
    menu_id: int,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    menu = load_seller_menu(db, tenant, menu_id)
    menu.photo_data = None
    menu.photo = None
    db.commit()
    return menu_response(load_seller_menu(db, tenant, menu.id))


@app.delete("/api/seller/menus/{menu_id}", status_code=204, tags=["seller"], dependencies=[Depends(csrf_protect)])
def delete_seller_menu(
    menu_id: int,
    db: Annotated[Session, Depends(get_db)],
    tenant: Annotated[Tenant, Depends(require_seller)],
):
    # Pesanan lama menyimpan salinan nama dan harga item, jadi riwayat tidak ikut berubah.
    menu = load_seller_menu(db, tenant, menu_id)
    db.delete(menu)
    db.commit()


# ---------------------------------------------------------------- admin (FR08)


@app.get("/api/admin/summary", tags=["admin"])
def admin_summary(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_admin)],
):
    today = now_wib().strftime("%Y-%m-%d")

    def count(query) -> int:
        return int(db.scalar(query) or 0)

    return {
        "date": today,
        "customers_today": count(
            sa.select(sa.func.count(sa.distinct(Order.device_id))).where(Order.pickup_date == today)
        ),
        "sellers_total": count(sa.select(sa.func.count(Tenant.id))),
        "sellers_active": count(
            sa.select(sa.func.count(Tenant.id)).join(User, Tenant.user_id == User.id).where(User.is_active.is_(True))
        ),
        "sellers_open": count(sa.select(sa.func.count(Tenant.id)).where(Tenant.is_open.is_(True))),
        "orders_today": count(sa.select(sa.func.count(Order.id)).where(Order.pickup_date == today)),
        "orders_in_progress": count(
            sa.select(sa.func.count(Order.id)).where(Order.status.in_(ACTIVE_STATUSES))
        ),
        "orders_completed_today": count(
            sa.select(sa.func.count(Order.id)).where(Order.pickup_date == today, Order.status == STATUS_SELESAI)
        ),
        "orders_not_collected_today": count(
            sa.select(sa.func.count(Order.id)).where(
                Order.pickup_date == today, Order.status == STATUS_TIDAK_DIAMBIL
            )
        ),
    }


@app.get("/api/admin/accounts", tags=["admin"])
def api_list_accounts(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_admin)],
):
    users = db.scalars(
        sa.select(User).options(joinedload(User.tenant)).order_by(User.created_at.desc(), User.id.desc())
    ).unique().all()
    return [account_payload(user) for user in users]


@app.post("/api/admin/accounts", status_code=201, tags=["admin"], dependencies=[Depends(csrf_protect)])
def api_create_account(
    payload: AccountCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_admin)],
):
    try:
        return account_payload(create_account(db, payload))
    except HTTPException:
        db.rollback()
        raise


@app.patch("/api/admin/accounts/{account_id}", tags=["admin"], dependencies=[Depends(csrf_protect)])
def api_update_account(
    account_id: int,
    payload: AccountUpdate,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    account = db.scalar(sa.select(User).options(joinedload(User.tenant)).where(User.id == account_id))
    if account is None:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan.")
    if account.id == admin.id and not payload.is_active:
        raise HTTPException(status_code=409, detail="Akun admin yang sedang dipakai tidak dapat dinonaktifkan.")
    account.is_active = payload.is_active
    db.commit()
    db.refresh(account)
    return account_payload(account)
