from .base import *  # noqa: F403

DATABASES = {"default": configured_database(required=True)}  # noqa: F405
DEBUG = False
