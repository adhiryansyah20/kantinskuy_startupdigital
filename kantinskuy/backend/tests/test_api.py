import base64
from datetime import datetime
import os
from pathlib import Path
import re
import secrets
import struct
import tempfile
import zlib

import pytest
import sqlalchemy as sa

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

TEST_DATABASE = Path(tempfile.gettempdir()) / f"kantinskuy-api-test-{os.getpid()}.sqlite3"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE.as_posix()}"
os.environ["ADMIN_PASSWORD"] = "admin12345"
os.environ["SECRET_KEY"] = "test-secret-key"

from backend.app import database, main  # noqa: E402
from backend.app.database import SessionLocal, engine  # noqa: E402
from backend.app.main import WIB, app, login_throttle, order_throttle  # noqa: E402
from backend.app.models import Tenant  # noqa: E402

ADMIN = ("admin@kantinskuy.local", "admin12345")
SELLER_SARI = ("busari@kantinskuy.local", "penjual123")
SELLER_JOKO = ("pakjoko@kantinskuy.local", "penjual123")
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=WIB)
SLOT = "12.00–12.15"  # jam 10.00 WIB: slot ini masih bisa dipesan
PAST_SLOT = "09.00–09.15"


def make_png_data_url(size: int = 32) -> str:
    """Membuat PNG valid (bukan base64 palsu) sebagai data URL untuk tes unggah QRIS."""
    raw = b"".join(
        b"\x00" + bytes((x * 7 + y * 13) % 256 for x in range(size * 3))
        for y in range(size)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = struct.pack(">I", len(data)) + kind + data
        return body + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + base64.b64encode(png).decode()


TINY_PNG = make_png_data_url()


@pytest.fixture(scope="session", autouse=True)
def remove_test_database():
    yield
    engine.dispose()
    if TEST_DATABASE.exists():
        TEST_DATABASE.unlink()


@pytest.fixture(autouse=True)
def fixed_clock_and_throttles(monkeypatch):
    # Waktu dikunci agar pengujian slot pickup tidak bergantung pada jam saat tes dijalankan.
    monkeypatch.setattr(main, "now_wib", lambda: NOW)
    login_throttle.reset()
    order_throttle.reset()
    yield
    login_throttle.reset()
    order_throttle.reset()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def new_device():
    """ID perangkat acak seperti yang dibuat browser pelanggan (tanpa akun)."""
    return {"X-Device-Id": secrets.token_hex(16)}


def login(test_client, credentials):
    response = test_client.post(
        "/api/auth/login", json={"identity": credentials[0], "password": credentials[1]}
    )
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": response.headers["x-csrf-token"]}


def menu_named(test_client, name, tenant=None):
    return next(
        item for item in test_client.get("/api/menu").json()
        if item["name"] == name and (tenant is None or item["tenant"] == tenant)
    )


def place_order(test_client, device=None, menu_name="Nasi Ayam Geprek", quantity=2, slot=SLOT, tenant=None, name="Adhi", **extra):
    menu = menu_named(test_client, menu_name, tenant)
    return test_client.post(
        "/api/orders",
        headers=device or new_device(),
        json={"items": [{"menu_id": menu["id"], "quantity": quantity}], "pickup_time": slot, "customer_name": name, **extra},
    )


# ------------------------------------------------------------------ katalog (publik, tanpa login)


def test_docs_health_and_public_catalog_match_proposal_mockup(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/health").json() == {"status": "ok", "database": "connected"}

    tenants = {item["name"]: item for item in client.get("/api/tenants").json()}
    assert set(tenants) >= {"Warung Bu Sari", "Mie Ayam Pak Joko", "Kedai Kopi Aren"}
    assert tenants["Warung Bu Sari"]["location"] == "Kantin Utama · Blok A-2"

    menus = client.get("/api/menu").json()
    assert next(item for item in menus if item["name"] == "Nasi Ayam Geprek")["price"] == "15000.00"
    # FR02: menu habis tetap tampil dan ditandai Habis (bukan disembunyikan).
    assert next(item for item in menus if item["name"] == "Soto Ayam")["is_available"] is False


def test_same_menu_name_can_exist_in_several_stalls_with_own_price(client):
    teh = [item for item in client.get("/api/menu").json() if item["name"] == "Es Teh Manis"]
    assert len({item["tenant_id"] for item in teh}) >= 3
    prices = {item["tenant"]: item["price"] for item in teh}
    assert prices["Warung Bu Sari"] == "4000.00"
    assert prices["Mie Ayam Pak Joko"] == "3500.00"
    assert prices["Kedai Kopi Aren"] == "4500.00"
    sari = next(item for item in teh if item["tenant"] == "Warung Bu Sari")
    only_sari = client.get("/api/menu", params={"tenant_id": sari["tenant_id"]}).json()
    assert {item["tenant"] for item in only_sari} == {"Warung Bu Sari"}
    assert len({item["id"] for item in teh}) == len(teh)
    order = place_order(client, menu_name="Es Teh Manis", tenant="Mie Ayam Pak Joko", slot="16.00–16.15").json()
    assert order["shop"] == "Mie Ayam Pak Joko" and order["total"] == 7000


def test_slots_follow_prep_time_and_are_public(client):
    tenant_id = client.get("/api/tenants").json()[0]["id"]
    slots = client.get(f"/api/tenants/{tenant_id}/slots").json()  # tanpa login
    labels = [slot["label"] for slot in slots]
    assert PAST_SLOT not in labels  # sudah lewat pada pukul 10.00
    assert labels[0] >= "10.00"
    assert all(slot["capacity"] >= 1 and slot["available"] for slot in slots)


# ------------------------------------------------------------------ pelanggan tanpa akun


def test_customer_orders_without_login_and_tracks_by_device(client):
    device = new_device()
    created = place_order(client, device, quantity=2, name="  Adhi   Ryansyah ", customer_phone="0812-3456-7890", note="Pedas level 2, sambal dipisah")
    assert created.status_code == 201
    order = created.json()
    assert re.fullmatch(r"KS-\d{4}", order["id"])
    assert order["customer"] == "Adhi Ryansyah" and order["customer_phone"] == "0812-3456-7890"
    assert order["total"] == 30000 and order["status"] == "Menunggu Konfirmasi"
    assert order["payment"] == "Tunai" and order["payment_status"] == "Belum dibayar"
    assert order["pickup"] == SLOT and order["pickup_date"] == "2026-12-18"
    assert order["created_at"].endswith("Z")
    assert [entry["status"] for entry in order["history"]] == ["Menunggu Konfirmasi"]

    mine = client.get("/api/my/orders", headers=device).json()
    assert [item["id"] for item in mine] == [order["id"]]
    # Perangkat lain tidak melihat pesanan ini.
    assert client.get("/api/my/orders", headers=new_device()).json() == []
    # Daftar pesanan penjual/admin tidak terbuka untuk umum.
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/admin/accounts").status_code == 401


def test_customer_input_is_validated(client):
    menu = menu_named(client, "Nasi Rames")
    body = {"items": [{"menu_id": menu["id"], "quantity": 1}], "pickup_time": SLOT, "customer_name": "Dina"}
    assert client.post("/api/orders", json=body).status_code == 400  # tanpa ID perangkat
    assert client.post("/api/orders", json=body, headers={"X-Device-Id": "pendek"}).status_code == 400
    assert client.get("/api/my/orders").status_code == 400
    assert client.post("/api/orders", json={k: v for k, v in body.items() if k != "customer_name"}, headers=new_device()).status_code == 422
    assert client.post("/api/orders", json={**body, "customer_name": "D"}, headers=new_device()).status_code == 422
    assert client.post("/api/orders", json={**body, "customer_phone": "abc"}, headers=new_device()).status_code == 422
    assert client.post("/api/orders", json={**body, "payment_method": "Kartu"}, headers=new_device()).status_code == 422
    # QRIS hanya bisa dipilih bila kios sudah mengunggah kode QRIS.
    assert client.post("/api/orders", json={**body, "payment_method": "QRIS"}, headers=new_device()).status_code == 409
    assert client.post("/api/orders", json=body, headers=new_device()).status_code == 201


def test_customer_can_cancel_only_before_seller_accepts_and_only_own_order(client):
    device = new_device()
    cancelled = place_order(client, device, "Es Teh Manis", quantity=1, slot="13.00–13.15", tenant="Warung Bu Sari").json()
    assert client.post(f"/api/orders/{cancelled['db_id']}/cancel", headers=new_device(), json={}).status_code == 404  # bukan pemiliknya
    result = client.post(f"/api/orders/{cancelled['db_id']}/cancel", headers=device, json={})
    assert result.status_code == 200 and result.json()["status"] == "Dibatalkan"
    assert [entry["status"] for entry in result.json()["history"]] == ["Menunggu Konfirmasi", "Dibatalkan"]
    assert client.post(f"/api/orders/{cancelled['db_id']}/cancel", headers=device, json={}).status_code == 409

    accepted_device = new_device()
    accepted = place_order(client, accepted_device, "Es Teh Manis", quantity=1, slot="13.15–13.30", tenant="Warung Bu Sari").json()
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_SARI)
        seller_client.patch(f"/api/orders/{accepted['db_id']}/status", headers=seller, json={"status": "Diproses"})
        assert any(item["title"] == "Pesanan dibatalkan" for item in seller_client.get("/api/notifications").json())
    assert client.post(f"/api/orders/{accepted['db_id']}/cancel", headers=accepted_device, json={}).status_code == 409


def test_abuse_limits_active_orders_per_device_and_orders_per_ip(client, monkeypatch):
    device = new_device()
    for index in range(main.MAX_ACTIVE_ORDERS_PER_DEVICE):
        slot = f"11.{index * 15:02d}–11.{(index + 1) * 15:02d}"
        assert place_order(client, device, "Es Jeruk", quantity=1, slot=slot).status_code == 201
    blocked = place_order(client, device, "Es Jeruk", quantity=1, slot="14.30–14.45")
    assert blocked.status_code == 409 and "pesanan berjalan" in blocked.json()["detail"]
    # Pembatas per IP (dilonggarkan untuk Wi-Fi kampus; dikecilkan di tes ini).
    monkeypatch.setattr(order_throttle, "limit", 2)
    order_throttle.reset()
    assert place_order(client, slot="14.30–14.45", menu_name="Es Jeruk", quantity=1).status_code == 201
    assert place_order(client, slot="14.30–14.45", menu_name="Es Jeruk", quantity=1).status_code == 201
    assert place_order(client, slot="14.30–14.45", menu_name="Es Jeruk", quantity=1).status_code == 429


def test_order_validation_rules_from_srs(client):
    # FR03: jam ambil wajib valid; slot lewat/ngawur ditolak.
    assert place_order(client, slot=PAST_SLOT).status_code == 422
    assert place_order(client, slot="25.00–25.15").status_code == 422
    rames = menu_named(client, "Nasi Rames")
    assert client.post("/api/orders", headers=new_device(), json={"items": [{"menu_id": rames["id"], "quantity": 1}], "customer_name": "Dina"}).status_code == 422
    # FR02: menu habis tidak dapat dipesan.
    sold_out = place_order(client, menu_name="Soto Ayam", quantity=1)
    assert sold_out.status_code == 409 and "Soto Ayam" in sold_out.json()["detail"]
    # Satu pesanan hanya dari satu kios.
    mixed = client.post(
        "/api/orders", headers=new_device(),
        json={"customer_name": "Dina", "items": [{"menu_id": rames["id"], "quantity": 1}, {"menu_id": menu_named(client, "Mie Ayam Bakso")["id"], "quantity": 1}], "pickup_time": SLOT},
    )
    assert mixed.status_code == 422
    assert place_order(client, quantity=51).status_code == 422


# ------------------------------------------------------------------ alur status oleh penjual (FR04, FR07)


def test_seller_status_flow_with_history_payment_and_customer_info(client):
    device = new_device()
    order = place_order(client, device, quantity=2, name="Adhi", customer_phone="081234567890", note="Pedas").json()
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_SARI)
        incoming = seller_client.get("/api/orders").json()
        assert all(item["shop"] == "Warung Bu Sari" for item in incoming)
        seller_order = next(item for item in incoming if item["id"] == order["id"])
        assert seller_order["customer"] == "Adhi" and seller_order["customer_phone"] == "081234567890"
        assert any(item["title"] == "Pesanan baru" for item in seller_client.get("/api/notifications").json())
        patch = lambda body: seller_client.patch(  # noqa: E731
            f"/api/orders/{seller_order['db_id']}/status", headers=seller, json=body
        )
        assert patch({"status": "Selesai"}).status_code == 409  # tidak boleh melompati tahap
        assert patch({"status": "Diproses"}).json()["status"] == "Diproses"
        paid = seller_client.patch(
            f"/api/orders/{seller_order['db_id']}/payment", headers=seller, json={"payment_status": "Sudah dibayar"}
        )
        assert paid.status_code == 200 and paid.json()["payment_status"] == "Sudah dibayar"
        assert patch({"status": "Siap Diambil"}).status_code == 200
        done = patch({"status": "Selesai"})
        assert done.status_code == 200
        assert [entry["status"] for entry in done.json()["history"]] == ["Menunggu Konfirmasi", "Diproses", "Siap Diambil", "Selesai"]
        assert patch({"status": "Diproses"}).status_code == 409  # status akhir
    # Pelanggan memantau lewat perangkatnya.
    assert client.get("/api/my/orders", headers=device).json()[0]["status"] == "Selesai"


def test_other_seller_cannot_touch_order(client):
    order = place_order(client, menu_name="Mie Ayam Bakso", quantity=1, slot="12.15–12.30").json()
    with TestClient(app) as other_seller:
        seller = login(other_seller, SELLER_SARI)  # bukan pemilik kios Mie Ayam Pak Joko
        assert other_seller.patch(f"/api/orders/{order['db_id']}/status", headers=seller, json={"status": "Diproses"}).status_code == 404
        assert other_seller.patch(f"/api/orders/{order['db_id']}/payment", headers=seller, json={"payment_status": "Sudah dibayar"}).status_code == 404


def test_rejection_reason_is_visible_to_customer(client):
    device = new_device()
    order = place_order(client, device, "Nasi Rames", quantity=1, slot="12.30–12.45").json()
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_SARI)
        rejected = seller_client.patch(f"/api/orders/{order['db_id']}/status", headers=seller, json={"status": "Ditolak", "reason": "Nasi habis"})
        assert rejected.status_code == 200
    mine = client.get("/api/my/orders", headers=device).json()[0]
    assert mine["status"] == "Ditolak" and mine["reason"] == "Nasi habis"


def test_uncollected_order_status_is_tracked_for_pilot_metric(client):
    order = place_order(client, menu_name="Es Jeruk", quantity=1, slot="12.45–13.00").json()
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_SARI)
        for status in ("Diproses", "Siap Diambil", "Tidak Diambil"):
            response = seller_client.patch(f"/api/orders/{order['db_id']}/status", headers=seller, json={"status": status})
            assert response.status_code == 200
        assert response.json()["status"] == "Tidak Diambil"
    with TestClient(app) as admin_client:
        login(admin_client, ADMIN)
        assert admin_client.get("/api/admin/summary").json()["orders_not_collected_today"] >= 1


def test_closed_stall_and_full_slot_block_orders(client):
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_JOKO)
        assert seller_client.patch("/api/seller/tenant", headers=seller, json={"slot_capacity": 0}).status_code == 422
        assert seller_client.patch("/api/seller/tenant", headers=seller, json={"slot_capacity": 1}).json()["slot_capacity"] == 1
        try:
            device = new_device()
            first = place_order(client, device, "Mie Ayam Biasa", quantity=1, slot="14.00–14.15")
            assert first.status_code == 201
            second = place_order(client, new_device(), "Mie Ayam Biasa", quantity=1, slot="14.00–14.15")
            assert second.status_code == 409 and "penuh" in second.json()["detail"]
            slots = client.get(f"/api/tenants/{menu_named(client, 'Mie Ayam Biasa')['tenant_id']}/slots").json()
            assert next(slot for slot in slots if slot["label"] == "14.00–14.15")["available"] is False
            # Pesanan yang dibatalkan melepas slot.
            client.post(f"/api/orders/{first.json()['db_id']}/cancel", headers=device, json={})
            assert place_order(client, new_device(), "Mie Ayam Biasa", quantity=1, slot="14.00–14.15").status_code == 201
        finally:
            seller_client.patch("/api/seller/tenant", headers=seller, json={"slot_capacity": 10})

        assert seller_client.patch("/api/seller/tenant", headers=seller, json={"is_open": False}).json()["is_open"] is False
        try:
            closed = place_order(client, new_device(), "Mie Ayam Biasa", quantity=1, slot="14.15–14.30")
            assert closed.status_code == 409 and "tutup" in closed.json()["detail"]
            assert next(item for item in client.get("/api/tenants").json() if item["name"] == "Mie Ayam Pak Joko")["is_open"] is False
        finally:
            seller_client.patch("/api/seller/tenant", headers=seller, json={"is_open": True})


# ------------------------------------------------------------------ auth: hanya penjual dan admin


def test_only_seller_and_admin_can_log_in_and_pages_are_separated(client):
    assert client.get("/api/seller/menus").status_code == 401
    assert client.get("/api/admin/summary").status_code == 401
    seller_headers = login(client, SELLER_SARI)
    assert client.get("/api/auth/me").json()["role"] == "penjual"
    assert client.get("/api/admin/summary").status_code == 403
    assert client.get("/api/seller/tenant").json()["name"] == "Warung Bu Sari"
    # Akun pelanggan tidak ada: pendaftaran dan login mahasiswa dihapus.
    assert client.post("/api/auth/register", json={"name": "X", "identity": "x@example.test", "role": "mahasiswa", "password": "password-123"}).status_code in (404, 405)
    assert client.get("/register").status_code == 404
    assert client.get("/mahasiswa/").status_code == 404
    assert seller_headers


def test_admin_manages_sellers_and_requires_csrf(client):
    assert client.get("/api/admin/accounts").status_code == 401
    headers = login(client, ADMIN)
    payload = {"name": "Penjual Test", "identity": "seller-test@example.test", "role": "penjual", "password": "password-test-456", "tenant_name": "Kios Test", "tenant_location": "Blok Z-1"}
    assert client.post("/api/admin/accounts", json=payload).status_code == 403  # tanpa CSRF
    assert client.post("/api/admin/accounts", headers=headers, json={**payload, "tenant_name": None, "tenant_location": None}).status_code == 422
    seller = client.post("/api/admin/accounts", headers=headers, json=payload)
    assert seller.status_code == 201 and seller.json()["tenant_name"] == "Kios Test"
    with SessionLocal() as db:
        tenant = db.scalar(sa.select(Tenant).where(Tenant.user_id == seller.json()["id"]))
        assert tenant is not None and tenant.is_open is False  # kios baru tertutup sampai penjual membukanya
        assert (tenant.prep_minutes, tenant.slot_capacity) == (10, 10)
    assert client.post("/api/admin/accounts", headers=headers, json={**payload, "role": "mahasiswa", "identity": "mhs@example.test"}).status_code == 422


def test_admin_summary_and_account_deactivation(client):
    headers = login(client, ADMIN)
    place_order(client, menu_name="Es Jeruk", quantity=1, slot="16.15–16.30")
    summary = client.get("/api/admin/summary").json()
    assert summary["sellers_total"] >= 3 and summary["customers_today"] >= 1
    assert {"orders_today", "orders_in_progress", "orders_completed_today"} <= set(summary)

    me = next(item for item in client.get("/api/admin/accounts").json() if item["email"] == ADMIN[0])
    assert client.patch(f"/api/admin/accounts/{me['id']}", json={"is_active": False}, headers=headers).status_code == 409

    created = client.post(
        "/api/admin/accounts", headers=headers,
        json={"name": "Penjual Sementara", "identity": "temp-seller@example.test", "role": "penjual", "password": "temp-seller-pass-1", "tenant_name": "Kios Sementara", "tenant_location": "Blok Y"},
    ).json()
    assert any(item["name"] == "Kios Sementara" for item in client.get("/api/tenants").json())
    off = client.patch(f"/api/admin/accounts/{created['id']}", json={"is_active": False}, headers=headers)
    assert off.status_code == 200 and off.json()["is_active"] is False
    assert not any(item["name"] == "Kios Sementara" for item in client.get("/api/tenants").json())
    with TestClient(app) as other:
        assert other.post("/api/auth/login", json={"identity": "temp-seller@example.test", "password": "temp-seller-pass-1"}).status_code == 401
    assert client.patch(f"/api/admin/accounts/{created['id']}", json={"is_active": True}, headers=headers).json()["is_active"] is True


def test_login_is_throttled_after_repeated_failures(client):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"identity": "ghost@example.test", "password": "salah"}).status_code == 401
    assert client.post("/api/auth/login", json={"identity": "ghost@example.test", "password": "salah"}).status_code == 429
    assert client.post("/api/auth/login", json={"identity": SELLER_SARI[0], "password": SELLER_SARI[1]}).status_code == 200


# ------------------------------------------------------------------ pembayaran tunai dan QRIS


def test_qris_requires_kios_qris_and_seller_confirms_payment(client):
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_JOKO)
        assert seller_client.put("/api/seller/qris", json={"image": TINY_PNG}).status_code == 403  # CSRF
        assert seller_client.put("/api/seller/qris", headers=seller, json={"image": "bukan-gambar" * 20}).status_code == 422
        stored = seller_client.put("/api/seller/qris", headers=seller, json={"image": TINY_PNG})
        assert stored.status_code == 200 and stored.json()["has_qris"] is True
        try:
            joko = next(item for item in client.get("/api/tenants").json() if item["name"] == "Mie Ayam Pak Joko")
            assert joko["has_qris"] is True
            assert client.get(f"/api/tenants/{joko['id']}/qris").headers["content-type"] == "image/png"
            device = new_device()
            order = place_order(client, device, "Mie Ayam Biasa", quantity=1, slot="16.30–16.45", payment_method="QRIS")
            assert order.status_code == 201
            assert order.json()["payment"] == "QRIS" and order.json()["qris"] is True
            paid = seller_client.patch(f"/api/orders/{order.json()['db_id']}/payment", headers=seller, json={"payment_status": "Sudah dibayar"})
            assert paid.json()["payment_status"] == "Sudah dibayar"
        finally:
            assert seller_client.delete("/api/seller/qris", headers=seller).json()["has_qris"] is False
    assert client.get(f"/api/tenants/{joko['id']}/qris").status_code == 404


# ------------------------------------------------------------------ penjual: kelola menu (FR06)


def test_seller_manages_own_menu(client):
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_JOKO)
        assert seller_client.post("/api/seller/menus", json={"name": "Es Teh", "price": 4000, "category": "Minuman"}).status_code == 403  # CSRF
        created = seller_client.post("/api/seller/menus", headers=seller, json={"name": "Es Teh Tawar", "price": 3000, "category": "Minuman", "description": "Dingin"})
        assert created.status_code == 201
        menu = created.json()
        assert menu["tenant"] == "Mie Ayam Pak Joko" and menu["is_available"] is True
        assert seller_client.post("/api/seller/menus", headers=seller, json={"name": "es teh tawar", "price": 3500, "category": "Minuman"}).status_code == 409
        assert seller_client.post("/api/seller/menus", headers=seller, json={"name": "Aneh", "price": 10, "category": "Minuman"}).status_code == 422
        assert seller_client.post("/api/seller/menus", headers=seller, json={"name": "Aneh", "price": 5000, "category": "Lainnya"}).status_code == 422

        edited = seller_client.patch(f"/api/seller/menus/{menu['id']}", headers=seller, json={"price": 3500, "is_available": False})
        assert edited.json()["price"] == "3500.00" and edited.json()["is_available"] is False
        public = next(item for item in client.get("/api/menu").json() if item["id"] == menu["id"])
        assert public["price"] == "3500.00" and public["is_available"] is False

        with TestClient(app) as rival:
            rival_headers = login(rival, SELLER_SARI)
            assert rival.patch(f"/api/seller/menus/{menu['id']}", headers=rival_headers, json={"price": 1000}).status_code == 404
            assert rival.delete(f"/api/seller/menus/{menu['id']}", headers=rival_headers).status_code == 404

        assert seller_client.delete(f"/api/seller/menus/{menu['id']}", headers=seller).status_code == 204
        assert menu["id"] not in [item["id"] for item in seller_client.get("/api/seller/menus").json()]


def test_seller_manages_shop_photo(client):
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_JOKO)
        assert seller_client.put("/api/seller/photo", json={"image": TINY_PNG}).status_code == 403  # CSRF
        assert seller_client.put("/api/seller/photo", headers=seller, json={"image": "bukan-gambar" * 20}).status_code == 422
        stored = seller_client.put("/api/seller/photo", headers=seller, json={"image": TINY_PNG})
        assert stored.status_code == 200 and stored.json()["photo_url"].startswith("/api/tenants/")
        try:
            joko = next(item for item in client.get("/api/tenants").json() if item["name"] == "Mie Ayam Pak Joko")
            assert joko["photo_url"] == stored.json()["photo_url"]
            image = client.get(joko["photo_url"])
            assert image.status_code == 200 and image.headers["content-type"] == "image/png"
            # Kios lain tidak ikut punya foto.
            sari = next(item for item in client.get("/api/tenants").json() if item["name"] == "Warung Bu Sari")
            assert sari["photo_url"] is None
            assert client.get(f"/api/tenants/{sari['id']}/photo").status_code == 404
        finally:
            removed = seller_client.delete("/api/seller/photo", headers=seller)
            assert removed.status_code == 200 and removed.json()["photo_url"] is None
    assert client.get(joko["photo_url"]).status_code == 404
    assert client.put("/api/seller/photo", json={"image": TINY_PNG}).status_code in (401, 403)  # tanpa login


def test_seller_manages_menu_photo(client):
    with TestClient(app) as seller_client:
        seller = login(seller_client, SELLER_JOKO)
        created = seller_client.post("/api/seller/menus", headers=seller, json={"name": "Es Campur Foto", "price": 8000, "category": "Minuman"}).json()
        assert created["photo_url"] is None
        path = f"/api/seller/menus/{created['id']}/photo"
        assert seller_client.put(path, json={"image": TINY_PNG}).status_code == 403  # CSRF
        assert seller_client.put(path, headers=seller, json={"image": "bukan-gambar" * 20}).status_code == 422
        assert seller_client.put(path, headers=seller, json={"image": "data:image/png;base64," + "A" * 101}).status_code == 422  # base64 rusak
        stored = seller_client.put(path, headers=seller, json={"image": TINY_PNG})
        assert stored.status_code == 200
        assert re.fullmatch(rf"/api/menu/{created['id']}/photo\?v=\d+", stored.json()["photo_url"])
        public = next(item for item in client.get("/api/menu").json() if item["id"] == created["id"])
        assert public["photo_url"] == stored.json()["photo_url"]
        image = client.get(f"/api/menu/{created['id']}/photo")  # publik, tanpa login
        assert image.status_code == 200 and image.headers["content-type"] == "image/png"
        assert image.content.startswith(b"\x89PNG")
        with TestClient(app) as rival:
            rival_headers = login(rival, SELLER_SARI)
            assert rival.put(path, headers=rival_headers, json={"image": TINY_PNG}).status_code == 404
            assert rival.delete(path, headers=rival_headers).status_code == 404
        removed = seller_client.delete(path, headers=seller)
        assert removed.status_code == 200 and removed.json()["photo_url"] is None
        assert client.get(f"/api/menu/{created['id']}/photo").status_code == 404
        assert seller_client.delete(f"/api/seller/menus/{created['id']}", headers=seller).status_code == 204


def test_seller_slot_overview_lists_usage(client):
    assert place_order(client, menu_name="Nasi Rames", quantity=1, slot="15.00–15.15").status_code == 201
    with TestClient(app) as seller_client:
        login(seller_client, SELLER_SARI)
        slots = seller_client.get("/api/seller/slots").json()
        assert next(slot for slot in slots if slot["label"] == "15.00–15.15")["used"] >= 1
        assert any(slot["past"] for slot in slots)


# ------------------------------------------------------------------ halaman HTML & PWA


def test_customer_page_is_public_and_login_is_for_staff(client):
    home = client.get("/")
    assert home.status_code == 200
    assert '"role": "customer"' in home.text and 'rel="manifest"' in home.text
    assert "Masuk penjual / admin" in home.text and 'class="logout-form"' not in home.text

    page = client.get("/login")
    assert page.status_code == 200 and 'name="csrf_token"' in page.text and 'href="/register"' not in page.text
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    login_response = client.post("/login", data={"identity": SELLER_SARI[0], "password": SELLER_SARI[1], "csrf_token": token}, follow_redirects=False)
    assert login_response.status_code == 303 and login_response.headers["location"] == "/penjual/"
    dashboard = client.get("/penjual/")
    assert dashboard.status_code == 200 and '"role": "seller"' in dashboard.text and '"user_id"' in dashboard.text
    assert 'class="logout-form"' in dashboard.text
    assert client.get("/admin-panel/", follow_redirects=False).headers["location"] == "/dashboard/"

    assert client.get("/sw.js").headers["service-worker-allowed"] == "/"
    manifest = client.get("/static/kantin/manifest.webmanifest")
    assert manifest.status_code == 200 and manifest.json()["short_name"] == "KantinSkuy"


def test_html_login_is_throttled_too(client):
    for _ in range(5):
        token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/login").text).group(1)
        assert client.post("/login", data={"identity": "ghost-html@example.test", "password": "x", "csrf_token": token}).status_code == 401
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/login").text).group(1)
    assert client.post("/login", data={"identity": "ghost-html@example.test", "password": "x", "csrf_token": token}).status_code == 429


# ------------------------------------------------------------------ migrasi database lama


def _use_legacy_engine(monkeypatch, tmp_path, orders_ddl):
    url = f"sqlite:///{(tmp_path / 'legacy.sqlite3').as_posix()}"
    legacy_engine = sa.create_engine(url)
    with legacy_engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE tenants (id INTEGER PRIMARY KEY, user_id INTEGER, name VARCHAR(100))"))
        connection.execute(sa.text(orders_ddl))
        connection.execute(sa.text("INSERT INTO kantinskuy_orders (id, order_number, status, created_at) VALUES (1, 'KS-AB12', 'Sedang diproses', '2026-11-30 17:30:00')"))
    monkeypatch.setattr(database, "engine", legacy_engine)
    monkeypatch.setattr(database, "DATABASE_URL", url)
    return legacy_engine


def test_legacy_database_is_migrated(monkeypatch, tmp_path):
    legacy_engine = _use_legacy_engine(monkeypatch, tmp_path, "CREATE TABLE kantinskuy_orders (id INTEGER PRIMARY KEY, order_number VARCHAR(30), status VARCHAR(30), created_at DATETIME)")
    database.migrate_schema()
    inspector = sa.inspect(legacy_engine)
    assert {"prep_minutes", "slot_capacity", "photo", "photo_data"} <= {column["name"] for column in inspector.get_columns("tenants")}
    assert {"payment_status", "note", "reason", "pickup_date", "customer_name", "customer_phone", "device_id"} <= {column["name"] for column in inspector.get_columns("kantinskuy_orders")}
    with legacy_engine.connect() as connection:
        row = connection.execute(sa.text("SELECT status, payment_status, pickup_date FROM kantinskuy_orders")).one()
    assert tuple(row) == ("Diproses", "Belum dibayar", "2026-12-01")  # 17.30 UTC = 00.30 WIB hari berikutnya
    legacy_engine.dispose()


def test_database_that_requires_customer_accounts_gives_clear_error(monkeypatch, tmp_path):
    legacy_engine = _use_legacy_engine(monkeypatch, tmp_path, "CREATE TABLE kantinskuy_orders (id INTEGER PRIMARY KEY, order_number VARCHAR(30), customer_id INTEGER NOT NULL DEFAULT 0, status VARCHAR(30), created_at DATETIME)")
    with pytest.raises(RuntimeError, match="db.sqlite3"):
        database.migrate_schema()
    legacy_engine.dispose()