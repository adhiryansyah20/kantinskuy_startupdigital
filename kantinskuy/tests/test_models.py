from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from app.enums import OrderStatus as S, PaymentStatus, Role
from app.extensions import db
from app.models import (InvalidStatusTransition, Notification, Order, OrderRuleError,
                        PasswordResetToken, User)


def make_order(d, tenant="t1", slot="s1", menus=("m1",)):
    o = Order(student=d["student"], tenant=d[tenant], slot=d[slot], pickup_date=d["today"],
              note="pedas")
    for m in menus:
        o.add_item(d[m], 2)
    db.session.add(o)
    o.submit()
    db.session.commit()
    return o


# ---------- pengguna ----------
def test_password_hashed_and_checked(data):
    u = data["student"]
    assert u.password_hash != "rahasia123" and u.check_password("rahasia123")
    assert not u.check_password("salah")


def test_user_needs_email_or_nim(app):
    db.session.add(User(name="x", password_hash="h", role=Role.MAHASISWA))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_email_nim_unique(data):
    db.session.add(User(name="dup", password_hash="h", nim="20241320050"))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_tenant_one_per_user(data):
    from app.models import Tenant
    db.session.add(Tenant(user=data["seller1"], name="Kios kedua"))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_anonymize_keeps_orders(data):
    o = make_order(data)
    data["student"].anonymize()
    db.session.commit()
    assert db.session.get(Order, o.id).student.deleted_at is not None


def test_reset_token(data):
    token, raw = PasswordResetToken.issue(data["student"])
    db.session.commit()
    assert PasswordResetToken.find_valid(raw) is token
    assert PasswordResetToken.find_valid("salah") is None


# ---------- pemesanan ----------
def test_submit_creates_number_history_and_seller_notification(data):
    o = make_order(data)
    assert o.order_number.startswith("KSK-")
    assert o.status == S.MENUNGGU_KONFIRMASI
    assert o.total_price == Decimal("30000")
    assert [h.status for h in o.status_history] == [S.MENUNGGU_KONFIRMASI]
    assert data["seller1"].notifications[0].order is o


def test_price_frozen_in_order_item(data):
    o = make_order(data)
    data["m1"].price = 99999
    db.session.commit()
    assert o.items[0].unit_price == Decimal("15000")
    assert o.total_price == Decimal("30000")


def test_br01_single_tenant(data):
    o = Order(student=data["student"], tenant=data["t1"], slot=data["s1"], pickup_date=data["today"])
    o.add_item(data["m1"])
    with pytest.raises(OrderRuleError):
        o.add_item(data["m2"])


def test_br02_closed_tenant_and_unavailable_menu(data):
    data["m1"].is_available = False
    o = Order(student=data["student"], tenant=data["t1"], slot=data["s1"], pickup_date=data["today"])
    with pytest.raises(OrderRuleError):
        o.add_item(data["m1"])
    data["t1"].is_open = False
    o.add_item(data["m1b"])
    with pytest.raises(OrderRuleError):
        o.submit()


def test_slot_quota_full(data):
    make_order(data)                                   # kuota s1 = 1
    o2 = Order(student=data["other"], tenant=data["t1"], slot=data["s1"], pickup_date=data["today"])
    o2.add_item(data["m1"])
    with pytest.raises(OrderRuleError, match="penuh"):
        o2.submit()


def test_cancelled_order_frees_quota(data):
    o = make_order(data)
    o.change_status(S.DIBATALKAN, actor=data["student"])
    db.session.commit()
    assert not data["s1"].is_full(data["today"])


# ---------- alur status ----------
def test_happy_path_and_notifications(data):
    o = make_order(data)
    seller, student = data["seller1"], data["student"]
    o.change_status(S.DIPROSES, seller)
    o.change_status(S.SIAP_DIAMBIL, seller)
    o.change_status(S.SELESAI, seller)
    db.session.commit()
    assert [h.status for h in o.status_history] == [
        S.MENUNGGU_KONFIRMASI, S.DIPROSES, S.SIAP_DIAMBIL, S.SELESAI]
    ready = [n for n in student.notifications if "siap diambil" in n.message]
    assert len(ready) == 1 and "Warung 1" in ready[0].message and "A-1" in ready[0].message
    assert o.is_final


def test_br05_no_jump_or_backward(data):
    o = make_order(data)
    with pytest.raises(InvalidStatusTransition):
        o.change_status(S.SIAP_DIAMBIL, data["seller1"])      # lompat
    o.change_status(S.DIPROSES, data["seller1"])
    with pytest.raises(InvalidStatusTransition):
        o.change_status(S.MENUNGGU_KONFIRMASI, data["seller1"])  # mundur


def test_br03_cancel_only_when_waiting(data):
    o = make_order(data)
    o.change_status(S.DIPROSES, data["seller1"])
    assert not o.can_be_cancelled_by_student
    with pytest.raises(InvalidStatusTransition):
        o.change_status(S.DIBATALKAN, data["student"])


def test_br04_reject_requires_reason(data):
    o = make_order(data)
    with pytest.raises(OrderRuleError):
        o.change_status(S.DITOLAK, data["seller1"])
    o.change_status(S.DITOLAK, data["seller1"], reason="Bahan habis")
    db.session.commit()
    assert o.rejection_reason == "Bahan habis"
    assert any("ditolak" in n.message and "Bahan habis" in n.message for n in data["student"].notifications)


def test_db_enforces_reject_reason(data):
    o = make_order(data)
    o.status = S.DITOLAK
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_actor_permissions(data):
    o = make_order(data)
    with pytest.raises(OrderRuleError):
        o.change_status(S.DIPROSES, data["student"])      # mahasiswa tak boleh memproses
    with pytest.raises(OrderRuleError):
        o.change_status(S.DIPROSES, data["seller2"])      # penjual lain
    with pytest.raises(OrderRuleError):
        o.change_status(S.DIBATALKAN, data["other"])      # mahasiswa lain
    o.change_status(S.DIBATALKAN, data["student"])
    assert any("dibatalkan" in n.message for n in data["seller1"].notifications)


def test_br06_not_picked_up(data):
    from datetime import timedelta
    from app.models import utcnow
    o = make_order(data)
    o.change_status(S.DIPROSES, data["seller1"])
    o.change_status(S.SIAP_DIAMBIL, data["seller1"])
    db.session.commit()
    assert not o.is_pickup_overdue(30)
    assert o.is_pickup_overdue(30, now=utcnow() + timedelta(minutes=31))
    o.change_status(S.TIDAK_DIAMBIL, actor=None)           # oleh sistem
    assert o.status == S.TIDAK_DIAMBIL


# ---------- pembayaran / notifikasi ----------
def test_payment_marks_order_paid(data):
    o = make_order(data)
    p = o.mark_paid(actor=data["seller1"])
    db.session.commit()
    assert o.payment_status == PaymentStatus.SUDAH_DIBAYAR and p.amount == o.total_price


def test_notification_mark_read(data):
    n = data["seller1"].notifications
    make_order(data)
    n[0].mark_read()
    assert n[0].is_read and n[0].read_at is not None


def test_relationships_roundtrip(data):
    o = make_order(data, menus=("m1", "m1b"))
    db.session.expire_all()
    o = db.session.get(Order, o.id)
    assert len(o.items) == 2 and o.tenant.user.role == Role.PENJUAL
    assert o in data["student"].orders and o in data["t1"].orders


def test_health_endpoint(app):
    r = app.test_client().get("/health")
    assert r.status_code == 200 and r.json["status"] == "ok"
