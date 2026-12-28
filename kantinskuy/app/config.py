"""Konfigurasi Flask KantinSkuy; nilai sensitif dibaca dari environment."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql://",
        1
    )

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")

    # SQLite is the local application database; MySQL settings are intentionally unused.
   SQLALCHEMY_DATABASE_URI = DATABASE_URL or URL.create(
    "sqlite",
    database=str(BASE_DIR / "db.sqlite3"),
)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}

    # --- Sesi & keamanan (NFR-03, NFR-05) ---
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False          # True di produksi (HTTPS)
    REMEMBER_COOKIE_DURATION = timedelta(days=7)
    WTF_CSRF_ENABLED = True

    # --- Upload foto menu (FR-11) ---
    UPLOAD_FOLDER = str(BASE_DIR / "app" / "static" / "uploads" / "menu")
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "2")) * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

    # --- Kebijakan bisnis ---
    PICKUP_TIMEOUT_MINUTES = int(os.getenv("PICKUP_TIMEOUT_MINUTES", "30"))  # BR-06
    APP_TIMEZONE = "Asia/Jakarta"

    # --- Akun admin awal ---
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Administrator")
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@kantinskuy.local")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "testing"


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True           # cookie hanya lewat HTTPS
    REMEMBER_COOKIE_SECURE = True


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
