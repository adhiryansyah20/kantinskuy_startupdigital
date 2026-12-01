"""Model database KantinSkuy.

Dirancang mengikuti SRS KantinSkuy v1.0:
  * Bagian 3.5  Kebutuhan Data   -> seluruh entitas & atribut utama
  * Bagian 3.2  Kebutuhan Fungsional (FR-xx)
  * Bagian 4    Aturan Bisnis (BR-xx) & alur status pesanan

Pemetaan entitas SRS -> kelas -> tabel MySQL
  Pengguna          -> User                 -> users
  Penjual / Tenant  -> Tenant               -> tenants
  (kategori menu)   -> Category             -> categories
  Menu              -> Menu                 -> menus
  Slot pengambilan  -> PickupSlot           -> pickup_slots
  Pesanan           -> Order                -> orders
  Item pesanan      -> OrderItem            -> order_items
  Riwayat status    -> OrderStatusHistory   -> order_status_history
  Notifikasi        -> Notification         -> notifications
  Transaksi         -> Payment              -> payments            (FR-23, FR-38, FR-39)
  (reset sandi)     -> PasswordResetToken   -> password_reset_tokens (FR-06)

Penambahan di luar tabel 3.5 SRS (alasannya ada di docs/CATATAN_RANCANGAN.md):
  Category, Payment, PasswordResetToken, Order.pickup_date, kolom soft-delete.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional

import sqlalchemy as sa
from flask_login import UserMixin
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .enums import (
    NotificationType,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    Role,
    TransactionStatus,
    enum_values,
)
from .extensions import db, login_manager


# --------------------------------------------------------------------------- #
# Utilitas
# --------------------------------------------------------------------------- #
def utcnow() -> datetime:
    """Waktu UTC tanpa tzinfo (MySQL DATETIME tidak menyimpan zona waktu)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _enum_col(enum_cls, length: int = 30) -> sa.Enum:
    """Enum disimpan sebagai VARCHAR berisi `value` (mudah dimigrasi di MySQL)."""
    return sa.Enum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=enum_values,
        validate_strings=True,
    )


def generate_order_number() -> str:
    """Nomor pesanan unik, mis. KSK-261130-A1B2C3 (FR-17)."""
    return f"KSK-{utcnow():%y%m%d}-{secrets.token_hex(3).upper()}"


class OrderRuleError(ValueError):
    """Pelanggaran aturan bisnis pesanan (BR-01..BR-06)."""


class InvalidStatusTransition(OrderRuleError):
    """Perubahan status tidak sesuai alur SRS 4.2 (BR-05)."""


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, default=utcnow, server_default=sa.func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime, default=utcnow, onupdate=utcnow,
        server_default=sa.func.now(), nullable=False,
    )


# --------------------------------------------------------------------------- #
# 1. Pengguna  (UC-01, FR-01..FR-06, FR-35)
# --------------------------------------------------------------------------- #
class User(UserMixin, TimestampMixin, db.Model):
    """Pengguna: mahasiswa, penjual, atau admin (dibedakan oleh `role`)."""

    __tablename__ = "users"
    __table_args__ = (
        sa.CheckConstraint(
            "email IS NOT NULL OR nim IS NOT NULL OR deleted_at IS NOT NULL",
            name="ck_users_email_or_nim",          # FR-01: email atau NIM
        ),
        sa.Index("ix_users_role_active", "role", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(100))
    email: Mapped[Optional[str]] = mapped_column(sa.String(120), unique=True)
    nim: Mapped[Optional[str]] = mapped_column(sa.String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(sa.String(255))     # FR-04
    role: Mapped[Role] = mapped_column(_enum_col(Role, 20), default=Role.MAHASISWA)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    deleted_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime)   # NFR-12

    # relasi
    tenant: Mapped[Optional["Tenant"]] = relationship(back_populates="user", uselist=False)
    orders: Mapped[list["Order"]] = relationship(
        back_populates="student", foreign_keys="Order.student_id"
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    reset_tokens: Mapped[list["PasswordResetToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    # --- kata sandi (FR-04, FR-05) ---
    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    # --- RBAC helper (FR-03, NFR-04) ---
    @property
    def is_mahasiswa(self) -> bool:
        return self.role == Role.MAHASISWA

    @property
    def is_dosen(self) -> bool:
        return self.role == Role.DOSEN

    @property
    def is_penjual(self) -> bool:
        return self.role == Role.PENJUAL

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def login_identity(self) -> str:
        return self.email or self.nim or ""

    def anonymize(self) -> None:
        """Hapus data pribadi tetapi pertahankan baris agar riwayat pesanan utuh (NFR-12)."""
        self.name = "Pengguna Terhapus"
        self.email = None
        self.nim = None
        self.is_active = False
        self.deleted_at = utcnow()
        self.password_hash = generate_password_hash(secrets.token_urlsafe(32))

    def __repr__(self) -> str:
        return f"<User {self.id} {self.role.value} {self.login_identity}>"


@login_manager.user_loader
def load_user(user_id: str) -> Optional[User]:
    user = db.session.get(User, int(user_id))
    return user if user and user.is_active else None


class PasswordResetToken(db.Model):
    """Token sekali pakai untuk reset kata sandi (FR-06, opsional).

    Yang disimpan hanya hash SHA-256; token mentah dikirim ke pengguna.
    """

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="reset_tokens")

    @staticmethod
    def _hash(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def issue(cls, user: User, valid_for: timedelta = timedelta(hours=1)) -> tuple["PasswordResetToken", str]:
        raw = secrets.token_urlsafe(32)
        token = cls(user=user, token_hash=cls._hash(raw), expires_at=utcnow() + valid_for)
        db.session.add(token)
        return token, raw

    @classmethod
    def find_valid(cls, raw: str) -> Optional["PasswordResetToken"]:
        token = db.session.scalar(sa.select(cls).where(cls.token_hash == cls._hash(raw)))
        if token and token.used_at is None and token.expires_at > utcnow():
            return token
        return None


# --------------------------------------------------------------------------- #
# 2. Penjual / Tenant  (UC-09, UC-12, FR-25, FR-34)
# --------------------------------------------------------------------------- #
class Tenant(TimestampMixin, db.Model):
    """Kios penjual di kantin. Satu akun User(role=penjual) memiliki satu kios."""

    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"), unique=True
    )
    name: Mapped[str] = mapped_column(sa.String(100))                 # nama kios
    location: Mapped[Optional[str]] = mapped_column(sa.String(150))   # lokasi di kantin
    description: Mapped[Optional[str]] = mapped_column(sa.String(255))
    is_open: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())  # FR-25

    user: Mapped[User] = relationship(back_populates="tenant")
    menus: Mapped[list["Menu"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    slots: Mapped[list["PickupSlot"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    orders: Mapped[list["Order"]] = relationship(back_populates="tenant")

    @property
    def is_accepting_orders(self) -> bool:
        """Toko buka dan akun penjual aktif (BR-02, FR-34)."""
        return bool(self.is_open and self.user and self.user.is_active)

    def __repr__(self) -> str:
        return f"<Tenant {self.id} {self.name!r}>"


# --------------------------------------------------------------------------- #
# 3. Kategori & Menu  (UC-02, UC-09, FR-07..FR-11, FR-24)
# --------------------------------------------------------------------------- #
class Category(db.Model):
    """Kategori menu (mis. Makanan Berat, Minuman, Snack) untuk filter FR-09."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(50), unique=True)

    menus: Mapped[list["Menu"]] = relationship(back_populates="category")

    def __repr__(self) -> str:
        return f"<Category {self.name!r}>"


class Menu(TimestampMixin, db.Model):
    __tablename__ = "menus"
    __table_args__ = (
        sa.CheckConstraint("price >= 0", name="ck_menus_price_nonneg"),
        sa.Index("ix_menus_tenant_available", "tenant_id", "is_available"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(sa.ForeignKey("tenants.id", ondelete="CASCADE"))
    category_id: Mapped[Optional[int]] = mapped_column(
        sa.ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(sa.String(100), index=True)
    price: Mapped[Decimal] = mapped_column(sa.Numeric(12, 2))
    description: Mapped[Optional[str]] = mapped_column(sa.String(255))
    photo: Mapped[Optional[str]] = mapped_column(sa.String(255))        # nama file foto (FR-11)
    is_available: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    # soft delete: menu yang pernah dipesan tidak boleh hilang dari riwayat (FR-24)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime)

    tenant: Mapped[Tenant] = relationship(back_populates="menus")
    category: Mapped[Optional[Category]] = relationship(back_populates="menus")
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="menu")

    @property
    def is_orderable(self) -> bool:
        """Menu tersedia & belum dihapus (FR-10). Status toko dicek terpisah (BR-02)."""
        return bool(self.is_available and self.deleted_at is None)

    def __repr__(self) -> str:
        return f"<Menu {self.id} {self.name!r} Rp{self.price}>"


# --------------------------------------------------------------------------- #
# 4. Slot pengambilan  (UC-04, FR-15, FR-19)
# --------------------------------------------------------------------------- #
class PickupSlot(db.Model):
    """Rentang jam pengambilan milik satu penjual, dengan kuota pesanan (opsional)."""

    __tablename__ = "pickup_slots"
    __table_args__ = (
        sa.UniqueConstraint("tenant_id", "start_time", "end_time", name="uq_slot_tenant_time"),
        sa.CheckConstraint("end_time > start_time", name="ck_slot_time_order"),
        sa.CheckConstraint("quota IS NULL OR quota > 0", name="ck_slot_quota_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(sa.ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    start_time: Mapped[time] = mapped_column(sa.Time)
    end_time: Mapped[time] = mapped_column(sa.Time)
    quota: Mapped[Optional[int]] = mapped_column(sa.Integer)      # NULL = tanpa batas (FR-19 opsional)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    tenant: Mapped[Tenant] = relationship(back_populates="slots")
    orders: Mapped[list["Order"]] = relationship(back_populates="slot")

    @property
    def label(self) -> str:
        return f"{self.start_time:%H:%M} - {self.end_time:%H:%M}"

    def used_quota(self, pickup_date: date, exclude_order_id: Optional[int] = None) -> int:
        """Jumlah pesanan yang memakai slot ini pada tanggal tertentu (yang masih aktif)."""
        stmt = sa.select(sa.func.count(Order.id)).where(
            Order.slot_id == self.id,
            Order.pickup_date == pickup_date,
            Order.status.notin_([OrderStatus.DITOLAK, OrderStatus.DIBATALKAN]),
        )
        if exclude_order_id is not None:
            stmt = stmt.where(Order.id != exclude_order_id)
        with db.session.no_autoflush:
            return db.session.scalar(stmt) or 0

    def is_full(self, pickup_date: date, exclude_order_id: Optional[int] = None) -> bool:
        """Alur alternatif A2 pada UC-03: slot penuh."""
        return self.quota is not None and self.used_quota(pickup_date, exclude_order_id) >= self.quota

    def __repr__(self) -> str:
        return f"<PickupSlot {self.id} tenant={self.tenant_id} {self.label}>"


# --------------------------------------------------------------------------- #
# 5. Pesanan  (UC-03, UC-05, UC-08, UC-10, UC-11, FR-12..FR-18, FR-20..FR-23)
# --------------------------------------------------------------------------- #

# SRS 4.2 - Alur status pesanan: status -> status berikutnya yang diizinkan (BR-05)
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.MENUNGGU_KONFIRMASI: {
        OrderStatus.DIPROSES, OrderStatus.DITOLAK, OrderStatus.DIBATALKAN,
    },
    OrderStatus.DIPROSES: {OrderStatus.SIAP_DIAMBIL},
    OrderStatus.SIAP_DIAMBIL: {OrderStatus.SELESAI, OrderStatus.TIDAK_DIAMBIL},
    OrderStatus.SELESAI: set(),
    OrderStatus.DITOLAK: set(),
    OrderStatus.DIBATALKAN: set(),
    OrderStatus.TIDAK_DIAMBIL: set(),
}
FINAL_STATUSES = frozenset(s for s, nxt in ALLOWED_TRANSITIONS.items() if not nxt)

# Siapa yang boleh memicu perubahan ke status tertentu (kolom "Diubah Oleh" SRS 4.2)
_SELLER_ONLY = {
    OrderStatus.DIPROSES, OrderStatus.DITOLAK, OrderStatus.SIAP_DIAMBIL, OrderStatus.SELESAI,
}


def _same_user(a: Optional[User], b: Optional[User]) -> bool:
    return a is not None and b is not None and (a is b or (a.id is not None and a.id == b.id))


class Order(TimestampMixin, db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        sa.CheckConstraint("total_price >= 0", name="ck_orders_total_nonneg"),
        # BR-04: pesanan ditolak wajib disertai alasan
        sa.CheckConstraint(
            "status <> 'ditolak' OR (rejection_reason IS NOT NULL AND rejection_reason <> '')",
            name="ck_orders_reject_reason",
        ),
        sa.Index("ix_orders_tenant_status", "tenant_id", "status"),
        sa.Index("ix_orders_student_created", "student_id", "created_at"),
        sa.Index("ix_orders_slot_date", "slot_id", "pickup_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(
        sa.String(30), unique=True, default=generate_order_number
    )
    student_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="RESTRICT"))
    tenant_id: Mapped[int] = mapped_column(sa.ForeignKey("tenants.id", ondelete="RESTRICT"))  # BR-01
    slot_id: Mapped[int] = mapped_column(sa.ForeignKey("pickup_slots.id", ondelete="RESTRICT"))
    pickup_date: Mapped[date] = mapped_column(sa.Date)             # tanggal pengambilan (PO)
    note: Mapped[Optional[str]] = mapped_column(sa.String(255))    # FR-14
    total_price: Mapped[Decimal] = mapped_column(sa.Numeric(12, 2), default=Decimal("0"))
    status: Mapped[OrderStatus] = mapped_column(
        _enum_col(OrderStatus), default=OrderStatus.MENUNGGU_KONFIRMASI
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        _enum_col(PaymentStatus), default=PaymentStatus.BELUM_DIBAYAR
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(sa.String(255))

    student: Mapped[User] = relationship(back_populates="orders", foreign_keys=[student_id])
    tenant: Mapped[Tenant] = relationship(back_populates="orders")
    slot: Mapped[PickupSlot] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order", cascade="all, delete-orphan",
        order_by="OrderStatusHistory.changed_at, OrderStatusHistory.id",
    )
    notifications: Mapped[list["Notification"]] = relationship(back_populates="order")
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )

    # ---- keranjang -> item (FR-12, FR-13, BR-01, BR-02) ----
    def add_item(self, menu: Menu, quantity: int = 1) -> "OrderItem":
        """Tambah menu ke pesanan; jumlah ditambahkan bila menu sudah ada."""
        with db.session.no_autoflush:     # Order belum lengkap, jangan di-flush dulu
            return self._add_item(menu, quantity)

    def _add_item(self, menu: Menu, quantity: int) -> "OrderItem":
        if quantity < 1:
            raise OrderRuleError("Jumlah harus minimal 1.")
        if self.tenant is None:
            self.tenant = menu.tenant
        elif menu.tenant is not self.tenant and menu.tenant_id != self.tenant.id:
            raise OrderRuleError("Satu pesanan hanya boleh berisi menu dari satu penjual.")  # BR-01
        if not menu.is_orderable:
            raise OrderRuleError(f"Menu '{menu.name}' sedang tidak tersedia.")              # FR-10
        for item in self.items:
            if item.menu is menu:
                item.quantity += quantity
                self.recalculate_total()
                return item
        item = OrderItem(menu=menu, quantity=quantity, unit_price=menu.price)  # harga dibekukan
        self.items.append(item)
        self.recalculate_total()
        return item

    def recalculate_total(self) -> Decimal:
        self.total_price = sum((i.subtotal for i in self.items), Decimal("0"))
        return self.total_price

    # ---- kirim pesanan (UC-03 langkah 5-6, FR-16, FR-17) ----
    def submit(self) -> None:
        """Validasi akhir lalu catat status awal 'Menunggu Konfirmasi' & beri tahu penjual."""
        with db.session.no_autoflush:
            self._submit()

    def _submit(self) -> None:
        if not self.items:
            raise OrderRuleError("Pesanan belum berisi menu.")
        if not self.tenant.is_accepting_orders:
            raise OrderRuleError("Toko sedang tutup.")                                       # BR-02
        if self.slot.tenant_id != self.tenant.id and self.slot.tenant is not self.tenant:
            raise OrderRuleError("Slot pengambilan bukan milik penjual ini.")
        if not self.slot.is_active:
            raise OrderRuleError("Slot pengambilan tidak aktif.")
        if self.pickup_date is None:
            raise OrderRuleError("Tanggal pengambilan wajib diisi.")
        if self.slot.is_full(self.pickup_date, exclude_order_id=self.id):
            raise OrderRuleError("Slot pengambilan sudah penuh, pilih slot lain.")           # A2
        for item in self.items:
            if not item.menu.is_orderable:
                raise OrderRuleError(f"Menu '{item.menu.name}' sudah tidak tersedia.")       # A1
        self.recalculate_total()
        self.status = OrderStatus.MENUNGGU_KONFIRMASI
        self.payment_status = PaymentStatus.BELUM_DIBAYAR
        self.status_history.append(OrderStatusHistory(status=self.status, changed_by=None))
        self.tenant.user.notifications.append(Notification(
            order=self, type=NotificationType.PESANAN_BARU,
            message=f"Pesanan baru {self.order_number} menunggu konfirmasi.",
        ))

    # ---- perubahan status (UC-08, UC-11, FR-18, FR-21, FR-22, FR-27..FR-29) ----
    def can_transition_to(self, new_status: OrderStatus) -> bool:
        return OrderStatus(new_status) in ALLOWED_TRANSITIONS[self.status]

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES

    @property
    def can_be_cancelled_by_student(self) -> bool:
        """BR-03: hanya saat 'Menunggu Konfirmasi'."""
        return self.status == OrderStatus.MENUNGGU_KONFIRMASI

    def change_status(
        self,
        new_status: OrderStatus,
        actor: Optional[User] = None,
        reason: Optional[str] = None,
    ) -> "OrderStatusHistory":
        """Ubah status sesuai alur SRS 4.2, catat riwayat & kirim notifikasi.

        actor=None berarti sistem (mis. penanda otomatis 'Tidak Diambil', BR-06).
        """
        new_status = OrderStatus(new_status)
        if new_status not in ALLOWED_TRANSITIONS[self.status]:                               # BR-05
            raise InvalidStatusTransition(
                f"Status '{self.status.label}' tidak dapat diubah menjadi '{new_status.label}'."
            )
        self._check_actor(new_status, actor)
        reason = (reason or "").strip() or None
        if new_status == OrderStatus.DITOLAK and not reason:                                 # BR-04
            raise OrderRuleError("Penolakan pesanan wajib disertai alasan.")

        self.status = new_status
        if new_status == OrderStatus.DITOLAK:
            self.rejection_reason = reason
        entry = OrderStatusHistory(status=new_status, changed_by=actor, note=reason)         # FR-27
        self.status_history.append(entry)
        self._notify(new_status, reason)
        return entry

    def _check_actor(self, new_status: OrderStatus, actor: Optional[User]) -> None:
        if new_status == OrderStatus.DIBATALKAN:
            if not _same_user(actor, self.student):
                raise OrderRuleError("Hanya pemesan yang dapat membatalkan pesanan.")
        elif new_status in _SELLER_ONLY:
            if not _same_user(actor, self.tenant.user):
                raise OrderRuleError("Hanya penjual pemilik pesanan yang dapat mengubah status ini.")
        elif new_status == OrderStatus.TIDAK_DIAMBIL:                  # Penjual / Sistem
            if actor is not None and not _same_user(actor, self.tenant.user):
                raise OrderRuleError("Hanya penjual atau sistem yang dapat menandai 'Tidak Diambil'.")

    def _notify(self, status: OrderStatus, reason: Optional[str]) -> None:
        no = self.order_number
        kios = self.tenant.name
        if status == OrderStatus.DIPROSES:
            target, ntype, msg = self.student, NotificationType.DIPROSES, f"Pesanan {no} sedang diproses oleh {kios}."
        elif status == OrderStatus.SIAP_DIAMBIL:                                             # FR-28
            lokasi = f" ({self.tenant.location})" if self.tenant.location else ""
            target, ntype = self.student, NotificationType.SIAP_DIAMBIL
            msg = f"Pesanan {no} siap diambil di {kios}{lokasi}."
        elif status == OrderStatus.DITOLAK:                                                  # FR-29
            target, ntype = self.student, NotificationType.DITOLAK
            msg = f"Pesanan {no} ditolak oleh {kios}. Alasan: {reason}"
        elif status == OrderStatus.DIBATALKAN:                                               # FR-29
            target, ntype = self.tenant.user, NotificationType.DIBATALKAN
            msg = f"Pesanan {no} dibatalkan oleh pemesan."
        elif status == OrderStatus.TIDAK_DIAMBIL:
            target, ntype = self.student, NotificationType.TIDAK_DIAMBIL
            msg = f"Pesanan {no} ditandai tidak diambil."
        else:                                                      # SELESAI: tanpa notifikasi
            return
        target.notifications.append(Notification(order=self, type=ntype, message=msg))

    # ---- BR-06: pesanan siap diambil tetapi tidak diambil ----
    @property
    def ready_at(self) -> Optional[datetime]:
        for entry in reversed(self.status_history):
            if entry.status == OrderStatus.SIAP_DIAMBIL:
                return entry.changed_at
        return None

    def is_pickup_overdue(self, timeout_minutes: int, now: Optional[datetime] = None) -> bool:
        ready = self.ready_at
        if self.status != OrderStatus.SIAP_DIAMBIL or ready is None:
            return False
        return (now or utcnow()) - ready >= timedelta(minutes=timeout_minutes)

    # ---- pembayaran (FR-23) ----
    def mark_paid(self, actor: Optional[User] = None, method: PaymentMethod = PaymentMethod.TUNAI) -> "Payment":
        """Penjual menandai pesanan sudah dibayar (di kantin) sekaligus mencatat transaksi."""
        if actor is not None and not _same_user(actor, self.tenant.user):
            raise OrderRuleError("Hanya penjual pemilik pesanan yang dapat menandai pembayaran.")
        payment = Payment(order=self, method=method, amount=self.total_price)
        db.session.add(payment)
        payment.mark_paid(confirmed_by=actor)
        return payment

    def __repr__(self) -> str:
        return f"<Order {self.order_number} {self.status.value}>"


class OrderItem(db.Model):
    __tablename__ = "order_items"
    __table_args__ = (
        sa.UniqueConstraint("order_id", "menu_id", name="uq_order_item_menu"),
        sa.CheckConstraint("quantity > 0", name="ck_order_items_qty_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_order_items_price_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(sa.ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    menu_id: Mapped[int] = mapped_column(sa.ForeignKey("menus.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[int] = mapped_column(sa.Integer, default=1)
    # Harga saat dipesan - tidak berubah walau harga menu diperbarui (SRS 3.5)
    unit_price: Mapped[Decimal] = mapped_column(sa.Numeric(12, 2))

    order: Mapped[Order] = relationship(back_populates="items")
    menu: Mapped[Menu] = relationship(back_populates="order_items")

    @property
    def subtotal(self) -> Decimal:
        return Decimal(self.unit_price or 0) * (self.quantity or 0)

    def __repr__(self) -> str:
        return f"<OrderItem order={self.order_id} menu={self.menu_id} x{self.quantity}>"


class OrderStatusHistory(db.Model):
    """Jejak setiap perubahan status beserta waktunya (FR-27)."""

    __tablename__ = "order_status_history"
    __table_args__ = (sa.Index("ix_history_order_time", "order_id", "changed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(sa.ForeignKey("orders.id", ondelete="CASCADE"))
    status: Mapped[OrderStatus] = mapped_column(_enum_col(OrderStatus))
    changed_by_id: Mapped[Optional[int]] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL")      # NULL = sistem
    )
    note: Mapped[Optional[str]] = mapped_column(sa.String(255))
    changed_at: Mapped[datetime] = mapped_column(sa.DateTime, default=utcnow, server_default=sa.func.now())

    order: Mapped[Order] = relationship(back_populates="status_history")
    changed_by: Mapped[Optional[User]] = relationship()

    def __repr__(self) -> str:
        return f"<History order={self.order_id} {self.status.value} @ {self.changed_at}>"


# --------------------------------------------------------------------------- #
# 6. Notifikasi dalam aplikasi  (UC-06, FR-28, FR-29)
# --------------------------------------------------------------------------- #
class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (sa.Index("ix_notif_user_read_time", "user_id", "is_read", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"))
    order_id: Mapped[Optional[int]] = mapped_column(
        sa.ForeignKey("orders.id", ondelete="SET NULL"), index=True
    )
    type: Mapped[NotificationType] = mapped_column(
        _enum_col(NotificationType), default=NotificationType.UMUM
    )
    message: Mapped[str] = mapped_column(sa.String(255))                   # isi
    is_read: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    created_at: Mapped[datetime] = mapped_column(sa.DateTime, default=utcnow, server_default=sa.func.now())
    read_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime)

    user: Mapped[User] = relationship(back_populates="notifications")
    order: Mapped[Optional[Order]] = relationship(back_populates="notifications")

    def mark_read(self) -> None:
        if not self.is_read:
            self.is_read = True
            self.read_at = utcnow()

    def __repr__(self) -> str:
        return f"<Notification {self.id} user={self.user_id} read={self.is_read}>"


# --------------------------------------------------------------------------- #
# 7. Transaksi pembayaran  (FR-23, FR-38, FR-39 - opsional / lanjutan)
# --------------------------------------------------------------------------- #
class Payment(TimestampMixin, db.Model):
    """Catatan transaksi pembayaran sebuah pesanan.

    MVP : penjual mencatat pembayaran manual di kantin (method=tunai/qris_kantin).
    Lanjutan: payment gateway (method=gateway) memakai provider & provider_ref.
    Satu pesanan boleh punya beberapa transaksi (mis. percobaan gagal lalu berhasil).
    """

    __tablename__ = "payments"
    __table_args__ = (sa.CheckConstraint("amount >= 0", name="ck_payments_amount_nonneg"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(sa.ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    method: Mapped[PaymentMethod] = mapped_column(_enum_col(PaymentMethod), default=PaymentMethod.TUNAI)
    status: Mapped[TransactionStatus] = mapped_column(
        _enum_col(TransactionStatus), default=TransactionStatus.PENDING
    )
    amount: Mapped[Decimal] = mapped_column(sa.Numeric(12, 2))
    provider: Mapped[Optional[str]] = mapped_column(sa.String(30))              # mis. midtrans / xendit
    provider_ref: Mapped[Optional[str]] = mapped_column(sa.String(100), unique=True)  # id transaksi gateway
    confirmed_by_id: Mapped[Optional[int]] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    paid_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime)

    order: Mapped[Order] = relationship(back_populates="payments")
    confirmed_by: Mapped[Optional[User]] = relationship()

    def mark_paid(self, confirmed_by: Optional[User] = None) -> None:
        self.status = TransactionStatus.PAID
        self.paid_at = utcnow()
        self.confirmed_by = confirmed_by
        self.order.payment_status = PaymentStatus.SUDAH_DIBAYAR

    def __repr__(self) -> str:
        return f"<Payment {self.id} order={self.order_id} {self.status.value} Rp{self.amount}>"
