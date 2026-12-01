import pytest
import sqlalchemy as sa

from app.enums import Role
from app.extensions import db
from app.models import Tenant, User


@pytest.mark.parametrize(
    ("role", "dashboard_path"),
    [
        (Role.MAHASISWA, "/mahasiswa/"),
        (Role.DOSEN, "/dosen/"),
        (Role.PENJUAL, "/penjual/"),
        (Role.ADMIN, "/admin-panel/"),
    ],
)
def test_login_opens_dashboard_for_account_role(app, data, role, dashboard_path):
    fixture_users = {
        Role.MAHASISWA: "student",
        Role.PENJUAL: "seller1",
        Role.ADMIN: "admin",
    }
    if role == Role.DOSEN:
        user = User(name="Dosen", email="dosen@example.test", role=Role.DOSEN)
    else:
        user = data[fixture_users[role]]
    if role == Role.DOSEN:
        user.set_password("rahasia123")
        db.session.add(user)
        db.session.commit()

    client = app.test_client()
    response = client.post(
        "/login",
        data={"identity": user.login_identity, "password": "rahasia123"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(dashboard_path)
    dashboard_response = client.get(dashboard_path)
    assert dashboard_response.status_code == 200
    assert user.name.encode() in dashboard_response.data
    assert b'class="logout-form"' in dashboard_response.data
    assert b"kantin/logout-confirm.js" in dashboard_response.data


def test_login_accepts_email_case_insensitively(app, data):
    client = app.test_client()

    response = client.post(
        "/login",
        data={"identity": data["other"].email.upper(), "password": "rahasia123"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/mahasiswa/")


def test_invalid_login_does_not_create_authenticated_session(app):
    client = app.test_client()

    response = client.post(
        "/login",
        data={"identity": "unknown@example.test", "password": "wrong-password"},
    )

    assert response.status_code == 200
    assert "Email/NIM atau kata sandi tidak valid.".encode() in response.data
    assert client.get("/dashboard/").headers["Location"].endswith("/login?next=%2Fdashboard%2F")


def test_dashboard_access_is_limited_to_the_users_role(app, data):
    client = app.test_client()
    client.post(
        "/login",
        data={
            "identity": data["student"].login_identity,
            "password": "rahasia123",
        },
    )

    response = client.get("/penjual/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard/")


def test_admin_can_create_accounts_and_seller_tenant(app, data):
    client = app.test_client()
    client.post(
        "/login",
        data={
            "identity": data["admin"].login_identity,
            "password": "rahasia123",
        },
    )

    response = client.post(
        "/admin/accounts/",
        data={
            "name": "Dosen Baru",
            "identity": "dosen-baru@example.test",
            "role": Role.DOSEN.value,
            "password": "password-kuat-123",
            "password_confirm": "password-kuat-123",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    lecturer = db.session.scalar(
        sa.select(User).where(User.email == "dosen-baru@example.test")
    )
    assert lecturer.role == Role.DOSEN
    assert lecturer.check_password("password-kuat-123")

    response = client.post(
        "/admin/accounts/",
        data={
            "name": "Penjual Baru",
            "identity": "penjual-baru@example.test",
            "role": Role.PENJUAL.value,
            "password": "password-kuat-456",
            "password_confirm": "password-kuat-456",
            "tenant_name": "Kios Baru",
            "tenant_location": "Blok Z-1",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    seller = db.session.scalar(
        sa.select(User).where(User.email == "penjual-baru@example.test")
    )
    assert seller.tenant == db.session.scalar(
        sa.select(Tenant).where(Tenant.name == "Kios Baru")
    )
