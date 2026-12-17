from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Role(str, Enum):
    MAHASISWA = "mahasiswa"
    DOSEN = "dosen"
    PENJUAL = "penjual"
    ADMIN = "admin"


class LoginRequest(BaseModel):
    identity: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class RegistrationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    identity: str = Field(min_length=1, max_length=120)
    role: Literal["mahasiswa", "dosen"]
    password: str = Field(min_length=10, max_length=128)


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


class MenuResponse(BaseModel):
    id: int
    name: str
    price: Decimal
    category: str | None
    tenant: str
    location: str | None
    is_available: bool


class OrderItemCreate(BaseModel):
    menu_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=50)


class OrderCreate(BaseModel):
    items: list[OrderItemCreate] = Field(min_length=1, max_length=100)
    pickup_time: str = Field(default="Segera", min_length=1, max_length=30)
    service_mode: Literal["Makan di tempat", "Dibungkus"] = "Dibungkus"
    payment_method: Literal["QRIS", "Tunai di kantin", "E-wallet"]


class GuestOrderCreate(OrderCreate):
    customer_name: str = Field(min_length=1, max_length=100)


class OrderStatusUpdate(BaseModel):
    status: Literal["Sedang diproses", "Siap diambil", "Selesai", "Ditolak"]
