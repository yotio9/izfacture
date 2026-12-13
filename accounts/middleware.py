"""Supabase cookie authentication for the private application."""

from __future__ import annotations

import time
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.http import url_has_allowed_host_and_scheme

from accounts import supabase_auth
from accounts.jwt import ExpiredSupabaseToken, InvalidSupabaseToken, verify_access_token
from billing.models import Profile

ACCESS_COOKIE = "sb_access"
REFRESH_COOKIE = "sb_refresh"


def clear_auth_cookies(response):
    for cookie in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(cookie, path="/", samesite="Lax")
    return response


def set_auth_cookies(response, auth):
    secure = not settings.DEBUG
    access = auth.get("access_token")
    refresh = auth.get("refresh_token")
    access_max_age = min(max(int(auth.get("expires_in", 3600)), 1), 3600)
    if access:
        response.set_cookie(
            ACCESS_COOKIE,
            access,
            max_age=access_max_age,
            httponly=True,
            secure=secure,
            samesite="Lax",
            path="/",
        )
    if refresh:
        response.set_cookie(
            REFRESH_COOKIE,
            refresh,
            max_age=60 * 60 * 24 * 30,
            httponly=True,
            secure=secure,
            samesite="Lax",
            path="/",
        )
    return response


def _login_response(request):
    if request.headers.get("HX-Request") == "true":
        response = HttpResponse(status=401)
        response["HX-Redirect"] = "/connexion"
        return clear_auth_cookies(response)
    candidate = request.get_full_path()
    if not url_has_allowed_host_and_scheme(candidate, {request.get_host()}):
        candidate = request.path
    target = "/connexion?" + urlencode({"next": candidate})
    return clear_auth_cookies(HttpResponseRedirect(target))


def user_for_claims(claims):
    """Create and load the internal User/Profile pair safely under concurrency."""
    user_model = get_user_model()
    username = f"sb_{claims.sub.hex}"
    try:
        with transaction.atomic():
            profile = Profile.objects.select_related("user").filter(
                supabase_user_id=claims.sub
            ).first()
            if profile:
                user = profile.user
                fields = []
                if user.email != claims.email:
                    user.email = claims.email
                    fields.append("email")
                if not user.is_active:
                    user.is_active = True
                    fields.append("is_active")
                if fields:
                    user.save(update_fields=fields)
                if profile.email != claims.email:
                    profile.email = claims.email
                    profile.save(update_fields=["email"])
                return user, profile

            user, _ = user_model.objects.get_or_create(
                username=username,
                defaults={"email": claims.email, "is_active": True},
            )
            if user.has_usable_password():
                user.set_unusable_password()
                user.save(update_fields=["password"])
            profile, _ = Profile.objects.get_or_create(
                user=user,
                defaults={"supabase_user_id": claims.sub, "email": claims.email},
            )
            if profile.supabase_user_id != claims.sub or profile.email != claims.email:
                profile.supabase_user_id = claims.sub
                profile.email = claims.email
                profile.save(update_fields=["supabase_user_id", "email"])
            return user, profile
    except IntegrityError:
        profile = Profile.objects.select_related("user").get(supabase_user_id=claims.sub)
        return profile.user, profile


class SupabaseAuthMiddleware:
    """Require a verified Supabase session for every /app/ request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/app/"):
            return self.get_response(request)

        access = request.COOKIES.get(ACCESS_COOKIE)
        refresh_token = request.COOKIES.get(REFRESH_COOKIE)
        refreshed = None
        try:
            if not access:
                raise InvalidSupabaseToken("Missing access cookie")
            try:
                claims = verify_access_token(access)
            except ExpiredSupabaseToken:
                if not refresh_token:
                    raise
                refreshed = supabase_auth.refresh(refresh_token)
                claims = verify_access_token(refreshed["access_token"])
            if claims.exp <= time.time() + 60 and refresh_token and not refreshed:
                refreshed = supabase_auth.refresh(refresh_token)
                claims = verify_access_token(refreshed["access_token"])
            request.user, profile = user_for_claims(claims)
        except (InvalidSupabaseToken, supabase_auth.SupabaseAuthError, KeyError, ValueError):
            return _login_response(request)

        if not profile.company_name and request.path != "/app/parametres/":
            if not request.session.get("onboarding_message_shown"):
                messages.info(
                    request,
                    "Bienvenue ! Renseignez le nom de votre entreprise pour commencer.",
                )
                request.session["onboarding_message_shown"] = True
            response = HttpResponseRedirect("/app/parametres/")
        else:
            response = self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        if refreshed:
            set_auth_cookies(response, refreshed)
        return response
