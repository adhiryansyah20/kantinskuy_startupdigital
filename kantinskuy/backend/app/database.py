import os
from collections.abc import Generator
from pathlib import Path

import sqlalchemy as sa
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(PROJECT_DIR / 'db.sqlite3').as_posix()}",
)
engine_options = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Kolom yang ditambahkan setelah versi awal. create_all() tidak mengubah tabel yang sudah ada,
# jadi kolom ini ditambahkan manual agar database lama (mis. db.sqlite3) tetap bisa dipakai.
_NEW_COLUMNS = {
    "tenants": {
        "prep_minutes": "INTEGER NOT NULL DEFAULT 10",
        "slot_capacity": "INTEGER NOT NULL DEFAULT 10",
        "qris_image": "TEXT",
        "photo": "VARCHAR(255)",
        "photo_data": "TEXT",
    },
    "menus": {
        "photo_data": "TEXT",
    },
    "kantinskuy_orders": {
        "pickup_date": "VARCHAR(10)",
        "payment_status": "VARCHAR(20) NOT NULL DEFAULT 'Belum dibayar'",
        "note": "VARCHAR(200)",
        "reason": "VARCHAR(200)",
        "customer_name": "VARCHAR(60) NOT NULL DEFAULT ''",
        "customer_phone": "VARCHAR(20)",
        "device_id": "VARCHAR(64)",
    },
}
_LEGACY_STATUS_NAMES = {
    "Menunggu konfirmasi": "Menunggu Konfirmasi",
    "Sedang diproses": "Diproses",
    "Siap diambil": "Siap Diambil",
}


def migrate_schema() -> None:
    inspector = sa.inspect(engine)
    if inspector.has_table("kantinskuy_orders"):
        legacy = [c for c in inspector.get_columns("kantinskuy_orders") if c["name"] == "customer_id"]
        if legacy and not legacy[0]["nullable"]:
            raise RuntimeError(
                "Database lama masih mewajibkan akun pelanggan (kolom customer_id). "
                "Pelanggan kini memesan tanpa akun. Hapus db.sqlite3 lalu jalankan ulang "
                "(isinya hanya data contoh), atau ekspor pesanan penting terlebih dahulu."
            )
    with engine.begin() as connection:
        for table, columns in _NEW_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    connection.execute(sa.text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        if inspector.has_table("kantinskuy_orders"):
            for old, new in _LEGACY_STATUS_NAMES.items():
                connection.execute(
                    sa.text("UPDATE kantinskuy_orders SET status = :new WHERE status = :old"),
                    {"new": new, "old": old},
                )
            if DATABASE_URL.startswith("sqlite"):
                connection.execute(
                    sa.text(
                        "UPDATE kantinskuy_orders SET pickup_date = date(created_at, '+7 hours') "
                        "WHERE pickup_date IS NULL"
                    )
                )


def create_tables() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    migrate_schema()
