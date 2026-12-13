import os

from .base import *  # noqa: F403

DATABASES = {
    "default": configured_database(  # noqa: F405
        migration=os.environ.get("DJANGO_MIGRATE") == "1",
    )
}
DEBUG = True
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
