import logging

import pytest
from django.test import RequestFactory

from accounts.models import AuthRateLimit
from accounts.rate_limit import is_rate_limited, log_login_failure


@pytest.mark.django_db
def test_rate_limit_is_shared_between_clients_and_counts_attempt_n_plus_one():
    first = RequestFactory().post("/connexion/submit", REMOTE_ADDR="203.0.113.12")
    second = RequestFactory().post("/connexion/submit", REMOTE_ADDR="203.0.113.12")
    assert all(
        not is_rate_limited(request, scope="login", email="owner@example.test")
        for request in (first, second, first, second, first)
    )
    assert is_rate_limited(second, scope="login", email="owner@example.test")
    assert AuthRateLimit.objects.count() == 2


@pytest.mark.django_db
def test_rate_limit_does_not_store_email_or_ip():
    request = RequestFactory().post("/connexion/submit", REMOTE_ADDR="203.0.113.21")
    is_rate_limited(request, scope="recovery", email="private@example.test")
    values = list(AuthRateLimit.objects.values_list("key_hash", flat=True))
    assert all("private" not in value and "203.0.113.21" not in value for value in values)
    assert all(len(value) == 64 for value in values)


def test_login_failure_log_contains_only_hashes(caplog):
    caplog.set_level(logging.WARNING, logger="accounts.security")
    request = RequestFactory().post("/connexion/submit", REMOTE_ADDR="203.0.113.90")
    log_login_failure(request, "person.secret@example.test")
    assert "person.secret@example.test" not in caplog.text
    assert "203.0.113.90" not in caplog.text
    assert "email_hash=" in caplog.text and "ip_hash=" in caplog.text
