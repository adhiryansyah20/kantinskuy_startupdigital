from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .database import Base

# Tahap pesanan sesuai SRS/Proposal: Menunggu Konfirmasi -> Diproses -> Siap Diambil -> Selesai,
# serta Ditolak (oleh penjual), Dibatalkan (oleh pemesan), dan Tidak Diambil (untuk metrik pilot).
STATUS_MENUNGGU = "Menunggu Konfirmasi"
STATUS_DIPROSES = "Diproses"
STATUS_SIAP = "Siap Diambil"
STATUS_SELESAI = "Selesai"
STATUS_DITOLAK = "Ditolak"
STATUS_DIBATALKAN = "Dibatalkan"
STATUS_TIDAK_DIAMBIL = "Tidak Diambil"
ACTIVE_STATUSES = (STATUS_MENUNGGU, STATUS_DIPROSES, STATUS_SIAP)
CLOSED_STATUSES = (STATUS_SELESAI, STATUS_DITOLAK, STATUS_DIBATALKAN, STATUS_TIDAK_DIAMBIL)
# Pesanan dengan status ini tidak lagi memakai kapasitas slot pickup.
SLOT_RELEASED_STATUSES = (STATUS_DITOLAK, STATUS_DIBATALKAN)

PAYMENT_UNPAID = "Belum dibayar"
PAYMENT_PAID = "Sudah dibayar"
PAYMENT_METHOD = "Tunai"
PAYMENT_QRIS = "QRIS"


def utcnow() -> datetime:
    """Waktu UTC tanpa tzinfo; seluruh kolom waktu disimpan dalam UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(120), unique=True)
    nim: Mapped[str | None] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="penjual")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    tenant: Mapped["Tenant | None"] = relationship(back_populates="user", uselist=False)

    @property
    def login_identity(self) -> str:
        return self.email or self.nim or ""

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(String(255))
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Estimasi waktu siap (menit) dan batas pesanan per slot pickup (strategi S-T di proposal).
    prep_minutes: Mapped[int] = mapped_column(nullable=False, default=10)
    slot_capacity: Mapped[int] = mapped_column(nullable=False, default=10)
    qris_image: Mapped[str | None] = mapped_column(Text)  # data URL gambar QRIS milik kios
    # Foto profil kios: photo = token versi (cache-busting URL), photo_data = data URL gambar.
    # photo_data deferred agar daftar kios tidak ikut memuat gambar.
    photo: Mapped[str | None] = mapped_column(String(255))
    photo_data: Mapped[str | None] = mapped_column(Text, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship(back_populates="tenant")
    menus: Mapped[list["Menu"]] = relationship(back_populates="tenant")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    menus: Mapped[list["Menu"]] = relationship(back_populates="category")


class Menu(Base):
    __tablename__ = "menus"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))
    # photo = token versi foto (untuk cache-busting URL), None bila menu belum punya foto.
    # photo_data = data URL gambar; deferred agar daftar menu tidak ikut memuat gambar.
    photo: Mapped[str | None] = mapped_column(String(255))
    photo_data: Mapped[str | None] = mapped_column(Text, deferred=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    tenant: Mapped[Tenant] = relationship(back_populates="menus")
    category: Mapped[Category | None] = relationship(back_populates="menus")


class Order(Base):
    __tablename__ = "kantinskuy_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    # Pelanggan tidak punya akun; pesanan dikenali lewat device_id (acak, disimpan di browser pemesan).
    customer_name: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    customer_phone: Mapped[str | None] = mapped_column(String(20))
    device_id: Mapped[str | None] = mapped_column(String(64), index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    items: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    total: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=STATUS_MENUNGGU)
    pickup_time: Mapped[str] = mapped_column(String(30), nullable=False)
    pickup_date: Mapped[str | None] = mapped_column(String(10))  # YYYY-MM-DD, zona WIB
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False, default=PAYMENT_METHOD)
    payment_status: Mapped[str] = mapped_column(String(20), nullable=False, default=PAYMENT_UNPAID)
    note: Mapped[str | None] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(String(200))  # alasan penolakan/pembatalan
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    tenant: Mapped[Tenant] = relationship()
    notifications: Mapped[list["Notification"]] = relationship(back_populates="order")
    history: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order", order_by="OrderStatusHistory.id", cascade="all, delete-orphan"
    )


class OrderStatusHistory(Base):
    """Tabel riwayat_status pada ERD proposal: satu baris per perubahan status."""

    __tablename__ = "kantinskuy_order_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("kantinskuy_orders.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    order: Mapped[Order] = relationship(back_populates="history")


class Notification(Base):
    __tablename__ = "kantinskuy_notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("kantinskuy_orders.id"))
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    user: Mapped[User] = relationship()
    order: Mapped[Order | None] = relationship(back_populates="notifications")
