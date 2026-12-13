"""Local test settings: never load a remote DATABASE_URL from .env."""

from .base import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
DEBUG = True
LOGO_STORAGE_BACKEND = "local"
SUPABASE_URL = "https://project.supabase.co"
SUPABASE_JWT_SECRET = "test-only-secret-with-more-than-32-bytes"

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
