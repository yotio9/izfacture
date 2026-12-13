"""Local test settings: never load a remote DATABASE_URL from .env."""

from .base import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
LOGO_STORAGE_BACKEND = "local"
