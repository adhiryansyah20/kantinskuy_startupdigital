import base64
import re
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MENU_CATEGORIES = ("Makanan Berat", "Makanan Ringan", "Minuman")


class Role(str, Enum):
    PENJUAL = "penjual"
    ADMIN = "admin"


class LoginRequest(BaseModel):
    identity: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None
    nim: str | None
    role: Role
    is_active: bool


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    identity: str = Field(min_length=1, max_length=120)
    role: Role
    password: str = Field(min_length=10, max_length=128)
    tenant_name: str | None = Field(default=None, max_length=100)
    tenant_location: str | None = Field(default=None, max_length=150)


class AccountUpdate(BaseModel):
    is_active: bool


class MenuResponse(BaseModel):
    id: int
    name: str
    price: Decimal
    category: str | None
    description: str | None = None
    tenant_id: int
    tenant: str
    location: str | None
    tenant_is_open: bool
    is_available: bool
    photo_url: str | None = None


class OrderItemCreate(BaseModel):
    menu_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=50)


PHONE_PATTERN = r"^[0-9+\-\s]{8,20}$"


class OrderCreate(BaseModel):
    # Pelanggan tidak punya akun: cukup nama (dan nomor HP opsional agar penjual bisa menghubungi).
    customer_name: str = Field(min_length=2, max_length=60)
    customer_phone: str | None = Field(default=None, max_length=20)
    items: list[OrderItemCreate] = Field(min_length=1, max_length=100)
    pickup_time: str = Field(min_length=1, max_length=30)  # label slot, mis. "12.00–12.15"
    note: str | None = Field(default=None, max_length=200)
    # MVP: pembayaran dilakukan langsung di kantin (tanpa payment gateway).
    payment_method: Literal["Tunai", "QRIS"] = "Tunai"

    @field_validator("customer_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Nama minimal 2 karakter.")
        return value

    @field_validator("customer_phone")
    @classmethod
    def clean_phone(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None
        if not re.fullmatch(PHONE_PATTERN, value):
            raise ValueError("Nomor HP tidak valid.")
        return value

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None


class OrderStatusUpdate(BaseModel):
    status: Literal["Diproses", "Siap Diambil", "Selesai", "Ditolak", "Tidak Diambil"]
    reason: str | None = Field(default=None, max_length=200)


class OrderCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=200)


class PaymentUpdate(BaseModel):
    payment_status: Literal["Belum dibayar", "Sudah dibayar"]


class TenantUpdate(BaseModel):
    is_open: bool | None = None
    prep_minutes: int | None = Field(default=None, ge=0, le=90)
    slot_capacity: int | None = Field(default=None, ge=1, le=100)


class MenuCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: int = Field(ge=500, le=1_000_000)
    category: Literal["Makanan Berat", "Makanan Ringan", "Minuman"]
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Nama menu wajib diisi.")
        return value


class MenuUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: int | None = Field(default=None, ge=500, le=1_000_000)
    category: Literal["Makanan Berat", "Makanan Ringan", "Minuman"] | None = None
    description: str | None = Field(default=None, max_length=255)
    is_available: bool | None = None


def _validate_image_data_url(value: str) -> str:
    if not re.fullmatch(r"data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+", value):
        raise ValueError("Berkas harus gambar PNG, JPG, atau WebP.")
    try:
        base64.b64decode(value.partition(",")[2], validate=True)
    except Exception:
        raise ValueError("Berkas gambar tidak valid.")
    return value


class QrisUpload(BaseModel):
    image: str = Field(min_length=100, max_length=600_000)

    @field_validator("image")
    @classmethod
    def must_be_image(cls, value: str) -> str:
        return _validate_image_data_url(value)


class MenuPhotoUpload(BaseModel):
    # Browser mengecilkan foto (maks. 640 px) sebelum dikirim, jadi batasnya cukup kecil.
    image: str = Field(min_length=100, max_length=400_000)

    @field_validator("image")
    @classmethod
    def must_be_image(cls, value: str) -> str:
        return _validate_image_data_url(value)
