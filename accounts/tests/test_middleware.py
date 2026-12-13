import uuid
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse

from accounts import middleware
from accounts.jwt import ExpiredSupabaseToken, InvalidSupabaseToken
from billing.models import Profile


@pytest.fixture
def request_factory():
    return RequestFactory()


def claims(exp=4102444800):
    return SimpleNamespace(sub=uuid.uuid4(), email="owner@example.test", exp=exp)


@pytest.mark.django_db
def test_private_route_requires_session_and_preserves_safe_next(request_factory):
    request = request_factory.get("/app/factures/?q=test")
    response = middleware.SupabaseAuthMiddleware(lambda request: HttpResponse("private"))(request)
    assert response.status_code == 302
    assert response["Location"] == "/connexion?next=%2Fapp%2Ffactures%2F%3Fq%3Dtest"
    assert "sb_access" in response.cookies
    assert response.cookies["sb_access"]["max-age"] == 0


def test_htmx_private_route_gets_redirect_header(request_factory):
    request = request_factory.get("/app/", HTTP_HX_REQUEST="true")
    response = middleware.SupabaseAuthMiddleware(lambda request: HttpResponse("private"))(request)
    assert response.status_code == 401
    assert response["HX-Redirect"] == "/connexion"


def test_public_route_skips_authentication(request_factory):
    request = request_factory.get("/connexion")
    response = middleware.SupabaseAuthMiddleware(lambda request: HttpResponse("public"))(request)
    assert response.content == b"public"


@override_settings(DEBUG=False)
def test_auth_cookies_are_secure_outside_debug(request_factory):
    response = middleware.set_auth_cookies(
        HttpResponse(),
        {"access_token": "access", "refresh_token": "refresh", "expires_in": 3600},
    )
    assert response.cookies[middleware.ACCESS_COOKIE]["secure"]
    assert response.cookies[middleware.REFRESH_COOKIE]["secure"]


@pytest.mark.django_db
def test_valid_token_creates_user_profile_without_password(request_factory, monkeypatch):
    user_claims = claims()
    monkeypatch.setattr(middleware, "verify_access_token", lambda token: user_claims)
    request = request_factory.get("/app/parametres/")
    request.COOKIES[middleware.ACCESS_COOKIE] = "opaque-access"
    response = middleware.SupabaseAuthMiddleware(
        lambda req: HttpResponse(str(req.user.pk))
    )(request)
    user = get_user_model().objects.get(username=f"sb_{user_claims.sub.hex}")
    profile = Profile.objects.get(supabase_user_id=user_claims.sub)
    assert request.user == user
    assert not user.has_usable_password()
    assert profile.email == user_claims.email
    assert response["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_valid_token_sets_secure_cookie_and_no_store(request_factory, monkeypatch):
    monkeypatch.setattr(middleware, "verify_access_token", lambda token: claims())
    request = request_factory.get("/app/parametres/")
    request.COOKIES[middleware.ACCESS_COOKIE] = "opaque-access"
    response = middleware.SupabaseAuthMiddleware(lambda req: HttpResponse())(request)
    assert response["Cache-Control"] == "private, no-store"
    assert not response.cookies  # Existing valid access token needs no rotation.


@pytest.mark.django_db
def test_expired_token_refreshes_once_and_sets_rotated_cookies(request_factory, monkeypatch):
    user_claims = claims()
    checks = iter([ExpiredSupabaseToken(), user_claims])

    def verify(token):
        result = next(checks)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(middleware, "verify_access_token", verify)
    refresh_calls = []
    monkeypatch.setattr(
        middleware.supabase_auth,
        "refresh",
        lambda token: refresh_calls.append(token)
        or {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 120},
    )
    request = request_factory.get("/app/parametres/")
    request.COOKIES.update({middleware.ACCESS_COOKIE: "old", middleware.REFRESH_COOKIE: "refresh"})
    response = middleware.SupabaseAuthMiddleware(lambda req: HttpResponse())(request)
    assert refresh_calls == ["refresh"]
    assert response.cookies[middleware.ACCESS_COOKIE].value == "new-access"
    assert response.cookies[middleware.ACCESS_COOKIE]["httponly"]
    assert response.cookies[middleware.REFRESH_COOKIE].value == "new-refresh"


def test_invalid_token_clears_cookies(request_factory, monkeypatch):
    monkeypatch.setattr(
        middleware,
        "verify_access_token",
        lambda token: (_ for _ in ()).throw(InvalidSupabaseToken()),
    )
    request = request_factory.get("/app/")
    request.COOKIES[middleware.ACCESS_COOKIE] = "bad-token"
    response = middleware.SupabaseAuthMiddleware(lambda req: HttpResponse())(request)
    assert response.cookies[middleware.ACCESS_COOKIE]["max-age"] == 0
    assert response.cookies[middleware.REFRESH_COOKIE]["max-age"] == 0


@pytest.mark.django_db
def test_every_declared_app_route_redirects_without_session():
    from korafacture.urls import urlpatterns

    client = Client()
    for pattern in urlpatterns:
        route = pattern.pattern._route
        if not route.startswith("app/"):
            continue
        kwargs = {name: 1 for name in pattern.pattern.converters}
        path = reverse(pattern.name, kwargs=kwargs) if pattern.name else f"/{route}"
        response = client.get(path)
        assert response.status_code == 302, (pattern.name, path, response.status_code)
        assert response["Location"].startswith("/connexion?next=")
