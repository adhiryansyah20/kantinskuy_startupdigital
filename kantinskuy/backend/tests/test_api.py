import os
from pathlib import Path
import re
import tempfile

import pytest
import sqlalchemy as sa

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

TEST_DATABASE = Path(tempfile.gettempdir()) / f"kantinskuy-api-test-{os.getpid()}.sqlite3"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE.as_posix()}"
os.environ["ADMIN_PASSWORD"] = "admin12345"

from backend.app.database import SessionLocal, engine  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.models import Tenant  # noqa: E402

assert TEST_DATABASE.name in str(engine.url)


@pytest.fixture(scope="session", autouse=True)
def remove_test_database():
    yield
    engine.dispose()
    if TEST_DATABASE.exists():
        TEST_DATABASE.unlink()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_docs_health_and_demo_menu_are_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/health").json() == {"status": "ok", "database": "connected"}
    menus = client.get("/api/menu")
    assert menus.status_code == 200
    assert any(item["name"] == "Nasi Goreng" for item in menus.json())


def test_role_login_and_admin_api_requirements(client):
    assert client.get("/api/admin/accounts").status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"identity": "admin@kantinskuy.local", "password": "admin12345"},
    )
    assert login.status_code == 200
    assert login.headers.get("x-csrf-token")
    assert login.json()["role"] == "admin"

    created = client.post(
        "/api/admin/accounts",
        json={
            "name": "Mahasiswa Test",
            "identity": "test@example.test",
            "role": "mahasiswa",
            "password": "password-test-123",
        },
    )
    assert created.status_code == 201
    assert created.json()["email"] == "test@example.test"
    assert created.json()["role"] == "mahasiswa"

    invalid_seller = client.post(
        "/api/admin/accounts",
        json={
            "name": "Penjual Test",
            "identity": "seller-test@example.test",
            "role": "penjual",
            "password": "password-test-456",
        },
    )
    assert invalid_seller.status_code == 422
    seller = client.post(
        "/api/admin/accounts",
        json={
            "name": "Penjual Test",
            "identity": "seller-test@example.test",
            "role": "penjual",
            "password": "password-test-456",
            "tenant_name": "Kios Test",
            "tenant_location": "Blok Z-1",
        },
    )
    assert seller.status_code == 201
    with SessionLocal() as db:
        tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == seller.json()["id"]))
        assert tenant is not None
        assert tenant.name == "Kios Test"


def test_student_cannot_manage_admin_accounts(client):
    login = client.post(
        "/api/auth/login",
        json={"identity": "20241320050", "password": "mahasiswa123"},
    )
    assert login.status_code == 200
    assert login.json()["role"] == "mahasiswa"
    assert client.get("/api/admin/accounts").status_code == 403


def test_order_checkout_status_updates_and_notifications_are_shared(client):
    student_login = client.post(
        "/api/auth/login",
        json={"identity": "20241320050", "password": "mahasiswa123"},
    )
    student_csrf = student_login.headers["x-csrf-token"]
    menus = client.get("/api/menu").json()
    menu = next(item for item in menus if item["name"] == "Nasi Goreng Spesial")
    other_shop_menu = next(item for item in menus if item["name"] == "Mie Ayam Bakso")

    created = client.post(
        "/api/orders",
        headers={"X-CSRF-Token": student_csrf},
        json={
            "items": [
                {"menu_id": menu["id"], "quantity": 2},
                {"menu_id": other_shop_menu["id"], "quantity": 1},
            ],
            "pickup_time": "12.00 – 12.30",
            "payment_method": "QRIS",
        },
    )
    assert created.status_code == 201
    assert len(created.json()) == 2
    order = next(item for item in created.json() if item["shop"] == "Warung Bu Siti")
    other_shop_order = next(item for item in created.json() if item["shop"] == "Mie Ayam Pak Darto")
    assert other_shop_order["total"] == 15000
    assert order["total"] == 36000
    assert order["status"] == "Menunggu konfirmasi"
    assert order["queue_number"] == "001"
    assert other_shop_order["queue_number"] == "001"
    assert order["queue_date"] == other_shop_order["queue_date"]
    assert order["service_mode"] == "Dibungkus"
    assert any(item["title"] == "Pesanan berhasil dibuat" for item in client.get("/api/notifications").json())

    with TestClient(app) as seller_client:
        seller_login = seller_client.post(
            "/api/auth/login",
            json={"identity": "siti@kantinskuy.local", "password": "penjual123"},
        )
        seller_csrf = seller_login.headers["x-csrf-token"]
        incoming = seller_client.get("/api/orders").json()
        assert all(item["shop"] == "Warung Bu Siti" for item in incoming)
        seller_order = next(item for item in incoming if item["id"] == order["id"])
        invalid_transition = seller_client.patch(
            f"/api/orders/{seller_order['db_id']}/status",
            headers={"X-CSRF-Token": seller_csrf},
            json={"status": "Selesai"},
        )
        assert invalid_transition.status_code == 409
        for next_status in ("Sedang diproses", "Siap diambil", "Selesai"):
            updated = seller_client.patch(
                f"/api/orders/{seller_order['db_id']}/status",
                headers={"X-CSRF-Token": seller_csrf},
                json={"status": next_status},
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == next_status

    buyer_order = next(item for item in client.get("/api/orders").json() if item["id"] == order["id"])
    assert buyer_order["status"] == "Selesai"
    assert any("selesai" in item["message"].lower() for item in client.get("/api/notifications").json())
    read_response = client.patch(
        "/api/notifications/read",
        headers={"X-CSRF-Token": student_csrf},
    )
    assert read_response.status_code == 200
    assert all(item["is_read"] for item in client.get("/api/notifications").json())

    with TestClient(app) as another_student:
        registration = another_student.post(
            "/api/auth/register",
            json={
                "name": "Mahasiswa Lain",
                "identity": "other-student@example.test",
                "role": "mahasiswa",
                "password": "other-student-password",
            },
        )
        assert registration.status_code == 201
        another_student.post(
            "/api/auth/login",
            json={"identity": "other-student@example.test", "password": "other-student-password"},
        )
        assert another_student.get("/api/orders").json() == []
        assert another_student.get("/api/notifications").json() == []


def test_order_creation_requires_login_and_csrf(client):
    response = client.post(
        "/api/orders",
        json={
            "items": [{"menu_id": 1, "quantity": 1}],
            "pickup_time": "12.00 – 12.30",
            "payment_method": "QRIS",
        },
    )
    assert response.status_code == 401

    client.post(
        "/api/auth/login",
        json={"identity": "20241320050", "password": "mahasiswa123"},
    )
    response = client.post(
        "/api/orders",
        json={
            "items": [{"menu_id": 1, "quantity": 1}],
            "pickup_time": "12.00 – 12.30",
            "payment_method": "QRIS",
        },
    )
    assert response.status_code == 403


def test_guest_checkout_creates_trackable_order_without_account(client):
    homepage = client.get("/")
    assert homepage.status_code == 200
    assert "guest_mode" in homepage.text
    csrf_token = re.search(r'"csrf_token":\s*"([^"]+)"', homepage.text).group(1)
    menu = client.get("/api/menu").json()[0]
    payload = {
        "items": [{"menu_id": menu["id"], "quantity": 2}],
        "payment_method": "Tunai di kantin",
        "service_mode": "Makan di tempat",
        "customer_name": "Pemesan Tamu",
    }

    assert client.post("/api/guest/orders", json=payload).status_code == 403
    created = client.post(
        "/api/guest/orders",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )
    assert created.status_code == 201
    order = created.json()[0]
    assert order["customer"] == "Pemesan Tamu"
    assert order["total"] == int(float(menu["price"])) * 2
    assert int(order["queue_number"]) > 0
    assert order["service_mode"] == "Makan di tempat"
    assert order["pickup"] == "Segera"
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/guest/orders").json()[0]["id"] == order["id"]

    second_order = client.post(
        "/api/guest/orders",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )
    assert second_order.status_code == 201
    next_order = second_order.json()[0]
    assert next_order["queue_date"] == order["queue_date"]
    assert int(next_order["queue_number"]) == int(order["queue_number"]) + 1

    with TestClient(app) as another_browser:
        assert another_browser.get("/api/guest/orders").json() == []

    with TestClient(app) as seller_client:
        seller_login = seller_client.post(
            "/api/auth/login",
            json={"identity": "siti@kantinskuy.local", "password": "penjual123"},
        )
        incoming = seller_client.get("/api/orders").json()
        seller_order = next(item for item in incoming if item["id"] == order["id"])
        assert seller_order["queue_number"] == order["queue_number"]
        assert seller_order["service_mode"] == "Makan di tempat"
        updated = seller_client.patch(
            f"/api/orders/{seller_order['db_id']}/status",
            headers={"X-CSRF-Token": seller_login.headers["x-csrf-token"]},
            json={"status": "Sedang diproses"},
        )
        assert updated.status_code == 200

    tracked_order = next(
        item for item in client.get("/api/guest/orders").json() if item["id"] == order["id"]
    )
    assert tracked_order["status"] == "Sedang diproses"


def test_queue_number_resets_per_tenant_and_date(client):
    from datetime import date

    from backend.app.main import next_queue_number

    with SessionLocal() as db:
        tenants = db.scalars(sa.select(Tenant).order_by(Tenant.id)).all()
        queue_day = date(2025, 1, 1)
        next_day = date(2025, 1, 2)
        assert next_queue_number(db, tenants[0].id, queue_day) == 1
        assert next_queue_number(db, tenants[0].id, queue_day) == 2
        assert next_queue_number(db, tenants[0].id, next_day) == 1
        assert next_queue_number(db, tenants[1].id, queue_day) == 1
        db.rollback()


@pytest.mark.parametrize(
    ("role", "identity", "dashboard_path"),
    [
        ("mahasiswa", "signup-student@example.test", "/mahasiswa/"),
        ("dosen", "signup-lecturer@example.test", "/dosen/"),
    ],
)
def test_public_registration_selects_consumer_role(client, role, identity, dashboard_path):
    page = client.get("/register")
    assert page.status_code == 200
    assert '<option value="mahasiswa"' in page.text
    assert '<option value="dosen"' in page.text

    csrf_token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    response = client.post(
        "/register",
        data={
            "name": "Akun Baru",
            "identity": identity,
            "role": role,
            "password": "signup-password-123",
            "password_confirm": "signup-password-123",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/login?registered=1"
    assert client.get("/api/auth/me").status_code == 401

    login_page = client.get(response.headers["location"])
    assert "Akun berhasil dibuat. Silakan login dengan akun baru.".encode() in login_page.content
    csrf_token = re.search(r'name="csrf_token" value="([^"]+)"', login_page.text).group(1)
    login = client.post(
        "/login",
        data={
            "identity": identity,
            "password": "signup-password-123",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert login.status_code == 303
    assert login.headers["location"] == dashboard_path
    assert client.get("/api/auth/me").json()["role"] == role


def test_api_registration_requires_a_separate_login(client):
    registration = client.post(
        "/api/auth/register",
        json={
            "name": "Pendaftar API",
            "identity": "api-signup@example.test",
            "role": "mahasiswa",
            "password": "signup-password-123",
        },
    )
    assert registration.status_code == 201
    assert client.get("/api/auth/me").status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"identity": "api-signup@example.test", "password": "signup-password-123"},
    )
    assert login.status_code == 200
    assert client.get("/api/auth/me").json()["email"] == "api-signup@example.test"


def test_public_registration_rejects_seller_and_admin_roles(client):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Akun Tidak Diizinkan",
            "identity": "not-consumer@example.test",
            "role": "penjual",
            "password": "signup-password-123",
        },
    )
    assert response.status_code == 422


def test_login_page_has_csrf_and_invalid_credentials_are_rejected(client):
    page = client.get("/login")
    assert page.status_code == 200
    assert 'href="/">← Kembali ke menu' in page.text
    assert 'name="csrf_token"' in page.text

    csrf_token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    login = client.post(
        "/login",
        data={
            "identity": "20241320050",
            "password": "mahasiswa123",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert login.status_code == 303
    assert login.headers["location"] == "/mahasiswa/"
    dashboard = client.get("/mahasiswa/")
    assert dashboard.status_code == 200
    assert '"role": "student"' in dashboard.text
    assert 'class="logout-form"' in dashboard.text
    assert '/static/kantin/logout-confirm.js' in dashboard.text
    assert client.get("/admin-panel/", follow_redirects=False).headers["location"] == "/dashboard/"

    response = client.post(
        "/api/auth/login",
        json={"identity": "unknown@example.test", "password": "wrong-password"},
    )
    assert response.status_code == 401
