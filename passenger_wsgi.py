"""Titik masuk untuk hosting cPanel (Setup Python App / Phusion Passenger)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wsgi import app as application  # noqa: E402,F401
