"""Titik masuk WSGI.

Pengembangan : flask run
Produksi     : gunicorn wsgi:app
"""
from app import create_app

app = create_app()
