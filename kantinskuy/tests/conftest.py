from datetime import date, time

import pytest

from app import create_app
from app.enums import Role
from app.extensions import db
from app.models import Category, Menu, PickupSlot, Tenant, User


@pytest.fixture()
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def data(app):
    """Satu mahasiswa, dua penjual (masing-masing 1 menu + 1 slot) dan admin."""
    def mk(name, role, **kw):
        u = User(name=name, role=role, **kw)
        u.set_password("rahasia123")
        db.session.add(u)
        return u

    student = mk("Mhs", Role.MAHASISWA, nim="20241320050")
    other_student = mk("Mhs2", Role.MAHASISWA, email="m2@x.id")
    seller1 = mk("Penjual1", Role.PENJUAL, email="p1@x.id")
    seller2 = mk("Penjual2", Role.PENJUAL, email="p2@x.id")
    admin = mk("Admin", Role.ADMIN, email="a@x.id")
    cat = Category(name="Makanan Berat")
    t1 = Tenant(user=seller1, name="Warung 1", location="A-1", is_open=True)
    t2 = Tenant(user=seller2, name="Warung 2", location="B-1", is_open=True)
    m1 = Menu(tenant=t1, name="Nasi Goreng", price=15000, category=cat)
    m1b = Menu(tenant=t1, name="Es Teh", price=4000)
    m2 = Menu(tenant=t2, name="Mie Ayam", price=13000, category=cat)
    s1 = PickupSlot(tenant=t1, start_time=time(12, 0), end_time=time(12, 30), quota=1)
    s2 = PickupSlot(tenant=t2, start_time=time(12, 0), end_time=time(12, 30))
    db.session.add_all([cat, t1, t2, m1, m1b, m2, s1, s2])
    db.session.commit()
    return dict(student=student, other=other_student, seller1=seller1, seller2=seller2,
                admin=admin, t1=t1, t2=t2, m1=m1, m1b=m1b, m2=m2, s1=s1, s2=s2,
                today=date.today())
