import httpx
import pytest

from accounts import supabase_auth


@pytest.fixture(autouse=True)
def supabase_env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-key")


def test_sign_in_sends_credentials_only_to_auth_api(monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return httpx.Response(
            200, json={"access_token": "token"}, request=httpx.Request(method, url)
        )

    monkeypatch.setattr(httpx, "request", request)
    assert supabase_auth.sign_in("person@example.test", "a-strong-password") == {
        "access_token": "token"
    }
    method, url, kwargs = calls[0]
    assert method == "POST" and url.endswith("/token?grant_type=password")
    assert kwargs["json"] == {"email": "person@example.test", "password": "a-strong-password"}
    assert kwargs["headers"]["apikey"] == "public-key"


def test_admin_delete_uses_service_key(monkeypatch):
    seen = {}

    def request(method, url, **kwargs):
        seen.update(method=method, url=url, headers=kwargs["headers"])
        return httpx.Response(204, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    assert supabase_auth.admin_delete_user("user-id") == {}
    assert seen["headers"]["apikey"] == "service-key"
    assert seen["url"].endswith("/admin/users/user-id")


def test_auth_error_is_sanitized(monkeypatch):
    def request(method, url, **kwargs):
        return httpx.Response(
            400,
            json={"error_code": "email_not_confirmed", "msg": "private provider detail"},
            request=httpx.Request(method, url),
        )

    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(supabase_auth.SupabaseAuthError) as exc:
        supabase_auth.sign_in("person@example.test", "password")
    assert exc.value.code == "email_not_confirmed"
    assert "private provider detail" not in str(exc.value)


def test_otp_type_is_allowlisted(monkeypatch):
    monkeypatch.setattr(httpx, "request", lambda *args, **kwargs: pytest.fail("unexpected request"))
    with pytest.raises(supabase_auth.SupabaseAuthError):
        supabase_auth.verify_otp("one-time-hash", "magiclink")
