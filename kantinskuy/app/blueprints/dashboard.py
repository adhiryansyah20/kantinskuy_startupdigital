from functools import wraps

import sqlalchemy as sa
from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..enums import Role
from ..extensions import db
from ..forms import AccountForm
from ..models import Tenant, User

bp = Blueprint("dashboard", __name__)

ROLE_ENDPOINTS = {
    Role.MAHASISWA: "dashboard.mahasiswa",
    Role.DOSEN: "dashboard.dosen",
    Role.PENJUAL: "dashboard.penjual",
    Role.ADMIN: "dashboard.admin",
}


def role_required(role):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role != role:
                flash("Akses dashboard tersebut tidak diizinkan.", "warning")
                return redirect(url_for("dashboard.home"))
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def _render_dashboard(role):
    tenant = current_user.tenant
    labels = {
        Role.MAHASISWA: "Mahasiswa",
        Role.DOSEN: "Dosen",
        Role.PENJUAL: "Penjual",
        Role.ADMIN: "Admin",
    }
    dashboard_context = {
        "role": role.value,
        "full_name": current_user.name,
        "role_label": labels[role],
        "email": current_user.email or "",
        "nim": current_user.nim or "",
        "seller_name": tenant.name if tenant else current_user.name,
        "seller_location": tenant.location if tenant and tenant.location else "",
        "accounts_url": url_for("dashboard.manage_accounts"),
    }
    return render_template("kantin/dashboard.html", dashboard_context=dashboard_context)


@bp.get("/dashboard/")
@login_required
def home():
    return redirect(url_for(ROLE_ENDPOINTS[current_user.role]))


@bp.get("/mahasiswa/")
@role_required(Role.MAHASISWA)
def mahasiswa():
    return _render_dashboard(Role.MAHASISWA)


@bp.get("/dosen/")
@role_required(Role.DOSEN)
def dosen():
    return _render_dashboard(Role.DOSEN)


@bp.get("/penjual/")
@role_required(Role.PENJUAL)
def penjual():
    return _render_dashboard(Role.PENJUAL)


@bp.get("/admin-panel/")
@role_required(Role.ADMIN)
def admin():
    return _render_dashboard(Role.ADMIN)


@bp.route("/admin/accounts/", methods=["GET", "POST"])
@role_required(Role.ADMIN)
def manage_accounts():
    form = AccountForm()
    if form.validate_on_submit():
        identity = form.identity.data.strip()
        email = identity.lower() if "@" in identity else None
        nim = identity if email is None else None
        existing = db.session.scalar(
            sa.select(User).where(
                User.email == email if email is not None else User.nim == nim
            )
        )
        if existing:
            form.identity.errors.append("Akun dengan email atau NIM tersebut sudah ada.")
        else:
            role = Role(form.role.data)
            account = User(
                name=form.name.data.strip(),
                email=email,
                nim=nim,
                role=role,
            )
            account.set_password(form.password.data)
            if role == Role.PENJUAL:
                account.tenant = Tenant(
                    name=form.tenant_name.data.strip(),
                    location=form.tenant_location.data.strip(),
                )
            db.session.add(account)
            db.session.commit()
            flash("Akun berhasil dibuat.", "success")
            return redirect(url_for("dashboard.manage_accounts"))

    users = db.session.scalars(sa.select(User).order_by(User.created_at.desc())).all()
    return render_template("kantin/accounts.html", form=form, users=users)
