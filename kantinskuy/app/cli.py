"""Perintah CLI: flask init-db | seed | create-admin."""
from datetime import time

import click
import sqlalchemy as sa
from flask import current_app

from .enums import Role
from .extensions import db
from .models import Category, Menu, PickupSlot, Tenant, User

DEFAULT_CATEGORIES = ["Makanan Berat", "Makanan Ringan", "Minuman", "Dessert"]
DEFAULT_SLOTS = [(time(9, 30), time(10, 0)), (time(11, 30), time(12, 0)),
                 (time(12, 0), time(12, 30)), (time(12, 30), time(13, 0))]


def _get_or_create_admin(name, email, password) -> User:
    admin = db.session.scalar(sa.select(User).where(User.email == email))
    if admin is None:
        if not password:
            password = click.prompt(
                "Kata sandi admin",
                hide_input=True,
                confirmation_prompt=True,
            )
        admin = User(name=name, email=email, role=Role.ADMIN)
        admin.set_password(password)
        db.session.add(admin)
    return admin


def register_cli(app):
    @app.cli.command("init-db")
    @click.option("--drop", is_flag=True, help="Hapus semua tabel dulu (HATI-HATI: data hilang).")
    def init_db(drop):
        """Buat semua tabel langsung dari model (alternatif cepat selain flask db upgrade)."""
        if drop:
            click.confirm("Semua tabel & data akan DIHAPUS. Lanjut?", abort=True)
            db.drop_all()
        db.create_all()
        click.echo("Tabel berhasil dibuat.")

    @app.cli.command("create-admin")
    @click.option("--name", default=None)
    @click.option("--email", default=None)
    @click.password_option(default=None, required=False)
    def create_admin(name, email, password):
        """Buat akun admin (default dari .env)."""
        cfg = current_app.config
        _get_or_create_admin(name or cfg["ADMIN_NAME"], email or cfg["ADMIN_EMAIL"],
                             password or cfg["ADMIN_PASSWORD"])
        db.session.commit()
        click.echo("Admin siap.")

    @app.cli.command("seed")
    @click.option("--demo", is_flag=True, help="Tambahkan juga contoh penjual, menu, dan slot.")
    def seed(demo):
        """Isi data awal: admin + kategori (+ data contoh dengan --demo)."""
        cfg = current_app.config
        _get_or_create_admin(cfg["ADMIN_NAME"], cfg["ADMIN_EMAIL"], cfg["ADMIN_PASSWORD"])
        cats = {}
        for name in DEFAULT_CATEGORIES:
            cat = db.session.scalar(sa.select(Category).where(Category.name == name))
            cats[name] = cat or Category(name=name)
            db.session.add(cats[name])

        if demo:
            demos = [
                ("Warung Bu Siti", "siti@kantinskuy.local", "Blok A-1", [
                    ("Nasi Goreng", 15000, "Makanan Berat"), ("Mie Ayam", 13000, "Makanan Berat"),
                    ("Es Teh Manis", 4000, "Minuman")]),
                ("Kedai Kopi Pak Budi", "budi@kantinskuy.local", "Blok B-3", [
                    ("Kopi Susu", 12000, "Minuman"), ("Roti Bakar", 10000, "Makanan Ringan")]),
            ]
            for kios, email, lokasi, menus in demos:
                if db.session.scalar(sa.select(User).where(User.email == email)):
                    continue
                user = User(name=kios, email=email, role=Role.PENJUAL)
                user.set_password("penjual123")
                tenant = Tenant(user=user, name=kios, location=lokasi, is_open=True)
                for nama, harga, kat in menus:
                    tenant.menus.append(Menu(name=nama, price=harga, category=cats[kat]))
                for start, end in DEFAULT_SLOTS:
                    tenant.slots.append(PickupSlot(start_time=start, end_time=end, quota=10))
                db.session.add(tenant)
            if not db.session.scalar(sa.select(User).where(User.nim == "20241320050")):
                mhs = User(name="Mahasiswa Contoh", nim="20241320050", email="mhs@kantinskuy.local")
                mhs.set_password("mahasiswa123")
                db.session.add(mhs)
        db.session.commit()
        click.echo("Seed selesai." + (" (termasuk data demo)" if demo else ""))
