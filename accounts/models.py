from django.db import models


class AuthRateLimit(models.Model):
    """Shared cross-worker counters; identifiers are HMAC digests, never raw values."""

    key_hash = models.CharField(max_length=64, primary_key=True)
    window_started = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
