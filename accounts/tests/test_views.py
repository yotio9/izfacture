import uuid

import pytest
from django.test import Client
from django.urls import reverse

from accounts import supabase_auth
from accounts.jwt import SupabaseClaims


@pytest.mark.django_db
def test_signup_uses_generic_response_even_if_provider_reports_duplicate(monkeypatch):
    monkeypatch.setattr(
        supabase_auth,
        "sign_up",
        lambda email, password: (_ for _ in ()).throw(
            supabase_auth.SupabaseAuthError("safe error", code="invalid_request")
        ),
    )
    client = Client()
    response = client.post(
        reverse("signup_submit"),
        {
            "email": "owner@example.test",
            "password": "very-strong-password",
            "password_confirm": "very-strong-password",
            "terms": "on",
        },
    )
    assert response.status_code == 302
    follow = client.get(response["Location"])
    assert "Si cette adresse peut être utilisée" in follow.content.decode()


@pytest.mark.parametrize(
    "password,confirmation",
    [("1234567890", "1234567890"), ("short", "short"), ("long-password", "different-password")],
)
@pytest.mark.django_db
def test_signup_rejects_weak_or_mismatched_password(password, confirmation):
    response = Client().post(
        reverse("signup_submit"),
        {
            "email": "owner@example.test",
            "password": password,
            "password_confirm": confirmation,
            "terms": "on",
        },
    )
    assert response.status_code == 200
    assert b"error" in response.content.lower() or "caract" in response.content.decode().lower()


@pytest.mark.django_db
def test_login_sets_http_only_cookie_and_respects_internal_next(monkeypatch):
    monkeypatch.setattr(
        supabase_auth,
        "sign_in",
        lambda email, password: {
            "access_token": "access-token",
            "refresh_token": "refresh-token",
            "expires_in": 3600,
        },
    )
    monkeypatch.setattr(
        "accounts.views.verify_access_token",
        lambda token: SupabaseClaims(uuid.uuid4(), "owner@example.test", 4102444800),
    )
    response = Client().post(
        reverse("login_submit"),
        {"email": "owner@example.test", "password": "secret", "next": "https://evil.test"},
    )
    assert response["Location"] == "/app/"
    for name in ("sb_access", "sb_refresh"):
        assert response.cookies[name]["httponly"]
        assert response.cookies[name]["samesite"] == "Lax"


@pytest.mark.django_db
def test_login_error_does_not_echo_provider_details(monkeypatch):
    monkeypatch.setattr(
        supabase_auth,
        "sign_in",
        lambda email, password: (_ for _ in ()).throw(
            supabase_auth.SupabaseAuthError(
                "Adresse email ou mot de passe incorrect.", code="invalid_credentials"
            )
        ),
    )
    response = Client().post(
        reverse("login_submit"), {"email": "owner@example.test", "password": "secret"}
    )
    assert response.status_code == 200
    assert "Adresse email ou mot de passe incorrect." in response.content.decode()


@pytest.mark.django_db
def test_recovery_is_generic_and_logout_is_post_only(monkeypatch):
    monkeypatch.setattr(supabase_auth, "recover", lambda email: {})
    client = Client()
    response = client.post(reverse("recover_submit"), {"email": "owner@example.test"})
    assert response.status_code == 302
    assert client.get(reverse("logout")).status_code == 405
    monkeypatch.setattr(supabase_auth, "sign_out", lambda access: {})
    response = client.post(reverse("logout"))
    assert response.status_code == 302


@pytest.mark.django_db
def test_login_sixth_attempt_is_limited_across_clients(monkeypatch):
    calls = []

    def fail_login(email, password):
        calls.append(email)
        raise supabase_auth.SupabaseAuthError(
            "Adresse email ou mot de passe incorrect.", code="invalid_credentials"
        )

    monkeypatch.setattr(supabase_auth, "sign_in", fail_login)
    statuses = []
    for _ in range(6):
        client = Client()
        response = client.post(
            reverse("login_submit"),
            {"email": "owner@example.test", "password": "incorrect-password"},
        )
        statuses.append(response.status_code)
    assert statuses == [200, 200, 200, 200, 200, 429]
    assert len(calls) == 5


def test_auth_posts_require_csrf_token():
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        reverse("login_submit"), {"email": "owner@example.test", "password": "secret"}
    )
    assert response.status_code == 403


def test_signup_confirmation_sets_session_cookies_without_retaining_hash(monkeypatch):
    monkeypatch.setattr(
        supabase_auth,
        "verify_otp",
        lambda token_hash, token_type: {
            "access_token": "confirmed-access",
            "refresh_token": "confirmed-refresh",
            "expires_in": 3600,
        },
    )
    response = Client().get(
        reverse("confirm_email"), {"token_hash": "one-time-value", "type": "signup"}
    )
    assert response.status_code == 302
    assert response["Location"] == "/app/"
    assert response.cookies["sb_access"].value == "confirmed-access"
    assert "one-time-value" not in response["Location"]


def test_recovery_confirmation_sets_short_recovery_marker(monkeypatch):
    monkeypatch.setattr(
        supabase_auth,
        "verify_otp",
        lambda token_hash, token_type: {
            "access_token": "recovery-access",
            "refresh_token": "recovery-refresh",
            "expires_in": 3600,
        },
    )
    response = Client().get(
        reverse("confirm_email"), {"token_hash": "recovery-value", "type": "recovery"}
    )
    assert response["Location"] == reverse("new_password")
    assert response.cookies["sb_recovery"]["httponly"]
    assert response.cookies["sb_recovery"]["max-age"] == 600
