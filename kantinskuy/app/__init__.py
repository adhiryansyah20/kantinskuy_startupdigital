"""Application factory KantinSkuy."""
import os

import sqlalchemy as sa
from flask import Flask, jsonify, redirect, url_for
from flask_login import current_user

from .config import config_by_name
from .extensions import csrf, db, login_manager, migrate


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.getenv("FLASK_ENV", "development")
    app = Flask(__name__)
    app.config.from_object(config_by_name.get(config_name, config_by_name["development"]))

    # --- ekstensi ---
    db.init_app(app)
    migrate.init_app(app, db)          # flask db init / migrate / upgrade
    login_manager.init_app(app)
    csrf.init_app(app)

    # Impor model agar terdaftar pada metadata (dibutuhkan Flask-Migrate)
    from . import models  # noqa: F401

    # --- CLI: flask init-db | seed | create-admin ---
    from .cli import register_cli
    register_cli(app)

    from .blueprints.auth import bp as auth_bp
    from .blueprints.dashboard import bp as dashboard_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)

    @app.get("/")
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard.home"))
        return redirect(url_for("auth.login"))

    @app.get("/health")
    def health():
        """Cek aplikasi & koneksi database."""
        try:
            db.session.execute(sa.text("SELECT 1"))
            return jsonify(status="ok", database="connected")
        except Exception as exc:  # noqa: BLE001
            return jsonify(status="error", database=str(exc.__class__.__name__)), 500

    return app
