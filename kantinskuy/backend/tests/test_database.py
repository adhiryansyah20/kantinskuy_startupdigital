import sqlalchemy as sa
from sqlalchemy import create_engine, inspect


def test_local_queue_date_uses_jakarta_timezone():
    from backend.app.database import _local_queue_date

    assert _local_queue_date("2026-01-01 17:30:00") == "2026-01-02"


def test_guest_order_schema_upgrade_preserves_existing_data():
    from backend.app.database import (
        _backfill_sqlite_queue_counters,
        _upgrade_sqlite_guest_orders,
    )
    from backend.app.models import TenantQueueCounter

    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE tenants (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql(
                """
                CREATE TABLE kantinskuy_orders (
                    id INTEGER NOT NULL PRIMARY KEY,
                    order_number VARCHAR(30) NOT NULL UNIQUE,
                    customer_id INTEGER NOT NULL REFERENCES users (id),
                    tenant_id INTEGER NOT NULL REFERENCES tenants (id),
                    items JSON NOT NULL,
                    total INTEGER NOT NULL,
                    status VARCHAR(30) NOT NULL,
                    pickup_time VARCHAR(30) NOT NULL,
                    payment_method VARCHAR(30) NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
                )
                """
            )
            connection.exec_driver_sql(
                "CREATE TABLE kantinskuy_notifications "
                "(id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES kantinskuy_orders (id))"
            )
            connection.exec_driver_sql(
                "CREATE TABLE kantinskuy_orders_new (id INTEGER PRIMARY KEY)"
            )
            connection.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
            connection.exec_driver_sql("INSERT INTO tenants (id) VALUES (1)")
            connection.exec_driver_sql(
                """
                INSERT INTO kantinskuy_orders (
                    id, order_number, customer_id, tenant_id, items, total,
                    status, pickup_time, payment_method, created_at
                ) VALUES (
                    1, 'KS-OLD', 1, 1, '[]', 1000, 'Selesai',
                    '12.00', 'Tunai', '2026-01-02 00:45:00'
                )
                """
            )
            connection.exec_driver_sql(
                """
                INSERT INTO kantinskuy_orders (
                    id, order_number, customer_id, tenant_id, items, total,
                    status, pickup_time, payment_method, created_at
                ) VALUES (
                    2, 'KS-OLDER', 1, 1, '[]', 1500, 'Selesai',
                    '12.00', 'Tunai', '2026-01-02 01:00:00'
                )
                """
            )
            connection.exec_driver_sql(
                "INSERT INTO kantinskuy_notifications (id, order_id) VALUES (1, 1)"
            )

        _upgrade_sqlite_guest_orders("kantinskuy_orders", engine)
        _upgrade_sqlite_guest_orders("kantinskuy_orders", engine)
        assert not inspect(engine).has_table("kantinskuy_orders_new")
        TenantQueueCounter.__table__.create(engine)
        _backfill_sqlite_queue_counters(engine)

        columns = inspect(engine).get_columns("kantinskuy_orders")
        customer_id = next(column for column in columns if column["name"] == "customer_id")
        assert customer_id["nullable"]
        assert {"guest_name", "guest_session_id"} <= {
            column["name"] for column in columns
        }
        with engine.connect() as connection:
            orders = connection.execute(
                sa.text(
                    "SELECT order_number, total, service_mode, queue_date, queue_number "
                    "FROM kantinskuy_orders ORDER BY id"
                )
            ).all()
            notification_order_id = connection.scalar(
                sa.text("SELECT order_id FROM kantinskuy_notifications WHERE id = 1")
            )
            counter = connection.scalar(
                sa.text(
                    "SELECT last_number FROM tenant_queue_counters "
                    "WHERE tenant_id = 1 AND queue_date = '2026-01-02'"
                )
            )
            foreign_key_errors = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
        assert [row[4] for row in orders] == [1, 2]
        assert all(row[3] == "2026-01-02" for row in orders)
        assert [row[:3] for row in orders] == [
            ("KS-OLD", 1000, "Dibungkus"),
            ("KS-OLDER", 1500, "Dibungkus"),
        ]
        assert notification_order_id == 1
        assert counter == 2
        assert not foreign_key_errors
    finally:
        engine.dispose()
