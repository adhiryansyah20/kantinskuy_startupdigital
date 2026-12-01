"""Instance ekstensi Flask (dibuat di sini agar tidak terjadi circular import)."""
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()

login_manager.login_view = "auth.login"          # blueprint auth dibuat pada tahap tampilan
login_manager.login_message = "Silakan login terlebih dahulu."
login_manager.login_message_category = "warning"
