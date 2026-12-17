import os
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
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


def create_tables() -> None:
    from . import models

    if engine.dialect.name == "sqlite":
        _upgrade_sqlite_guest_orders(models.Order.__tablename__, engine)
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        _backfill_sqlite_queue_counters(engine)


def _upgrade_sqlite_guest_orders(table_name: str, database_engine: Engine) -> None:
    inspector = inspect(database_engine)
    if not inspector.has_table(table_name):
        return

    columns = {column["name"]: column for column in inspector.get_columns(table_name)}
    guest_columns = {
        "guest_name",
        "guest_session_id",
        "service_mode",
        "queue_date",
        "queue_number",
    }
    customer_id = columns.get("customer_id")
    if guest_columns.issubset(columns) and customer_id and customer_id["nullable"]:
        return

    with database_engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        try:
            with connection.begin():
                staging_table = connection.scalar(
                    text(
                        "SELECT COUNT(*) FROM sqlite_master "
                        "WHERE type='table' AND name='kantinskuy_orders_new'"
                    )
                )
                if staging_table:
                    staged_rows = connection.scalar(
                        text("SELECT COUNT(*) FROM kantinskuy_orders_new")
                    )
                    if staged_rows:
                        raise RuntimeError(
                            "Tabel migrasi kantinskuy_orders_new berisi data; "
                            "migrasi dihentikan agar data tidak tertimpa."
                        )
                    connection.exec_driver_sql("DROP TABLE kantinskuy_orders_new")
                connection.exec_driver_sql(
                    """
                    CREATE TABLE kantinskuy_orders_new (
                        id INTEGER NOT NULL PRIMARY KEY,
                        order_number VARCHAR(30) NOT NULL UNIQUE,
                        customer_id INTEGER REFERENCES users (id),
                        tenant_id INTEGER NOT NULL REFERENCES tenants (id),
                        items JSON NOT NULL,
                        total INTEGER NOT NULL,
                        status VARCHAR(30) NOT NULL,
                        service_mode VARCHAR(30) NOT NULL DEFAULT 'Dibungkus',
                        pickup_time VARCHAR(30) NOT NULL,
                        payment_method VARCHAR(30) NOT NULL,
                        guest_name VARCHAR(100),
                        guest_session_id VARCHAR(64),
                        queue_date DATE NOT NULL,
                        queue_number INTEGER NOT NULL,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                        CONSTRAINT uq_order_tenant_daily_queue
                            UNIQUE (tenant_id, queue_date, queue_number)
                    )
                    """
                )
                rows = connection.exec_driver_sql(
                    f"SELECT * FROM {table_name} ORDER BY tenant_id, created_at, id"
                ).mappings().all()
                resolved_rows = []
                existing_max: dict[tuple[int, str], int] = {}
                for row in rows:
                    queue_date = (
                        str(row["queue_date"])
                        if "queue_date" in columns and row["queue_date"] is not None
                        else _local_queue_date(row["created_at"])
                    )
                    queue_number = (
                        int(row["queue_number"])
                        if "queue_number" in columns and row["queue_number"] is not None
                        else None
                    )
                    key = (row["tenant_id"], queue_date)
                    if queue_number is not None:
                        existing_max[key] = max(existing_max.get(key, 0), queue_number)
                    resolved_rows.append((row, key, queue_number))

                insert_columns = (
                    "id", "order_number", "customer_id", "tenant_id", "items", "total",
                    "status", "service_mode", "pickup_time", "payment_method",
                    "guest_name", "guest_session_id", "queue_date", "queue_number",
                    "created_at", "updated_at",
                )
                placeholders = ", ".join("?" for _ in insert_columns)
                insert_sql = (
                    f"INSERT INTO kantinskuy_orders_new "
                    f"({', '.join(insert_columns)}) VALUES ({placeholders})"
                )
                for row, key, queue_number in resolved_rows:
                    if queue_number is None:
                        queue_number = existing_max.get(key, 0) + 1
                        existing_max[key] = queue_number
                    connection.exec_driver_sql(
                        insert_sql,
                        (
                            row["id"],
                            row["order_number"],
                            row.get("customer_id"),
                            row["tenant_id"],
                            row["items"],
                            row["total"],
                            row["status"],
                            row.get("service_mode") or "Dibungkus",
                            row["pickup_time"],
                            row["payment_method"],
                            row.get("guest_name"),
                            row.get("guest_session_id"),
                            key[1],
                            queue_number,
                            row["created_at"],
                            row["updated_at"],
                        ),
                    )
                connection.exec_driver_sql(f"DROP TABLE {table_name}")
                connection.exec_driver_sql(
                    f"ALTER TABLE kantinskuy_orders_new RENAME TO {table_name}"
                )
                connection.exec_driver_sql(
                    "CREATE INDEX ix_kantinskuy_orders_guest_session_id "
                    "ON kantinskuy_orders (guest_session_id)"
                )
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def _local_queue_date(created_at: datetime | str) -> str:
    value = created_at if isinstance(created_at, datetime) else datetime.fromisoformat(str(created_at))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(ZoneInfo("Asia/Jakarta")).date().isoformat()


def _backfill_sqlite_queue_counters(database_engine: Engine) -> None:
    with database_engine.begin() as connection:
        queue_maxima = connection.exec_driver_sql(
            """
            SELECT tenant_id, queue_date, MAX(queue_number)
            FROM kantinskuy_orders
            GROUP BY tenant_id, queue_date
            """
        ).all()
        for tenant_id, queue_date, last_number in queue_maxima:
            connection.exec_driver_sql(
                """
                INSERT INTO tenant_queue_counters (tenant_id, queue_date, last_number)
                VALUES (?, ?, ?)
                ON CONFLICT (tenant_id, queue_date) DO UPDATE
                SET last_number = MAX(last_number, excluded.last_number)
                """,
                (tenant_id, queue_date, last_number),
            )
