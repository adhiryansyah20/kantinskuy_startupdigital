import sqlalchemy as sa
from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_user, logout_user

from ..extensions import db
from ..enums import Role
from ..forms import LoginForm
from ..models import User

bp = Blueprint("auth", __name__)

ROLE_ENDPOINTS = {
    Role.MAHASISWA: "dashboard.mahasiswa",
    Role.DOSEN: "dashboard.dosen",
    Role.PENJUAL: "dashboard.penjual",
    Role.ADMIN: "dashboard.admin",
}


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))

    form = LoginForm()
    if form.validate_on_submit():
        identity = form.identity.data.strip()
        user = db.session.scalar(
            sa.select(User).where(
                sa.or_(
                    sa.func.lower(User.email) == identity.lower(),
                    User.nim == identity,
                )
            )
        )
        if user and user.is_active and user.check_password(form.password.data):
            login_user(user)
            return redirect(url_for(ROLE_ENDPOINTS[user.role]))
        flash("Email/NIM atau kata sandi tidak valid.", "danger")

    return render_template("kantin/login.html", form=form)


@bp.post("/logout")
def logout():
    if current_user.is_authenticated:
        logout_user()
    return redirect(url_for("auth.login"))
