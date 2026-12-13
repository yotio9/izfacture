"""Database-backed rate limits shared by all Django workers."""

import hashlib
import hmac
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import AuthRateLimit

logger = logging.getLogger("accounts.security")
RATE_LIMIT = 5
WINDOW = timedelta(minutes=15)


def _digest(kind: str, value: str) -> str:
    message = f"{kind}:{value}".encode("utf-8", errors="replace")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


def log_login_failure(request, email: str) -> None:
    """Log only stable hashes of the network address and normalized email."""
    ip = request.META.get("REMOTE_ADDR", "unknown")
    email_hash = _digest("email", email.strip().casefold())
    ip_hash = _digest("ip", ip)
    logger.warning("auth_login_failed ip_hash=%s email_hash=%s", ip_hash, email_hash)


def is_rate_limited(request, *, scope: str, email: str, limit: int = RATE_LIMIT) -> bool:
    """Count an attempt per IP and per email, returning true on attempt N+1."""
    now = timezone.now()
    ip = request.META.get("REMOTE_ADDR", "unknown")
    digests = {
        _digest(f"{scope}:ip", ip),
        _digest(f"{scope}:email", email.strip().casefold()),
    }
    AuthRateLimit.objects.filter(window_started__lt=now - timedelta(days=1)).delete()
    limited = False
    for digest in digests:
        with transaction.atomic():
            AuthRateLimit.objects.get_or_create(
                key_hash=digest, defaults={"window_started": now, "attempts": 0}
            )
            bucket = AuthRateLimit.objects.select_for_update().get(key_hash=digest)
            if now - bucket.window_started >= WINDOW:
                bucket.window_started = now
                bucket.attempts = 0
            bucket.attempts += 1
            bucket.save(update_fields=["window_started", "attempts"])
            limited = limited or bucket.attempts > limit
    return limited
