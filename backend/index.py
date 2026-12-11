"""Entrypoint Vercel. Vercel mencari variabel `app` di index.py pada akar proyek.

Di VPS dan laptop, API tetap dijalankan dengan: uvicorn skripsi_server.api:app
"""
from skripsi_server.api import app  # noqa: F401
