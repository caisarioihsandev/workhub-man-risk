"""Titik masuk server produksi.
Windows : waitress-serve --listen=0.0.0.0:8080 wsgi:app
Linux   : gunicorn -w 3 -b 0.0.0.0:8080 wsgi:app
"""
try:  # baca file .env bila python-dotenv terpasang
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from workhub import create_app

app = create_app()
