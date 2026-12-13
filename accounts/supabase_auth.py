"""Small server-side client for the Supabase Auth HTTP API."""

from __future__ import annotations

import os
from urllib.parse import quote

import httpx


class SupabaseAuthError(Exception):
    """Safe, user-facing error returned by a Supabase Auth operation."""

    def __init__(self, message: str, *, code: str = "unavailable") -> None:
        super().__init__(message)
        self.code = code


_MESSAGES = {
    "invalid_credentials": "Adresse email ou mot de passe incorrect.",
    "email_not_confirmed": "Confirmez votre adresse email avant de vous connecter.",
    "weak_password": "Choisissez un mot de passe d’au moins 10 caractères.",
    "rate_limit": "Trop de tentatives. Réessayez un peu plus tard.",
    "unavailable": "Le service est temporairement indisponible. Réessayez plus tard.",
    "invalid_request": "Les informations fournies ne sont pas valides.",
}


def _config() -> tuple[str, str, str]:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not anon_key:
        raise RuntimeError("SUPABASE_URL et SUPABASE_ANON_KEY sont requis pour Supabase Auth.")
    return url, anon_key, service_key


def _request(method: str, path: str, *, token: str | None = None, admin: bool = False, **kwargs):
    url, anon_key, service_key = _config()
    key = service_key if admin else anon_key
    if admin and not key:
        raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY est requis pour cette opération.")
    headers = {"apikey": key, "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = httpx.request(
            method, f"{url}/auth/v1/{path.lstrip('/')}", headers=headers, timeout=8.0, **kwargs
        )
    except httpx.HTTPError as exc:
        raise SupabaseAuthError(_MESSAGES["unavailable"]) from exc
    if response.status_code >= 400:
        _raise_api_error(response)
    if response.status_code == 204 or not response.content:
        return {}
    try:
        return response.json()
    except ValueError as exc:
        raise SupabaseAuthError(_MESSAGES["unavailable"]) from exc


def _raise_api_error(response: httpx.Response) -> None:
    """Map API errors without retaining or displaying their raw bodies."""
    try:
        data = response.json()
        code_text = " ".join(
            str(data.get(key, "")) for key in ("error", "error_code", "code", "msg", "message")
        ).lower()
    except (ValueError, AttributeError):
        code_text = ""
    status = response.status_code
    if "email_not_confirmed" in code_text or "email not confirmed" in code_text:
        code = "email_not_confirmed"
    elif any(
        term in code_text for term in ("invalid login", "invalid_credentials", "invalid password")
    ):
        code = "invalid_credentials"
    elif any(
        term in code_text for term in ("weak_password", "password should be", "password must")
    ):
        code = "weak_password"
    elif status == 429 or "rate limit" in code_text or "too many" in code_text:
        code = "rate_limit"
    elif status in {400, 422}:
        code = "invalid_request"
    else:
        code = "unavailable"
    raise SupabaseAuthError(_MESSAGES[code], code=code)


def sign_up(email: str, password: str) -> dict:
    return _request("POST", "signup", json={"email": email, "password": password})


def sign_in(email: str, password: str) -> dict:
    return _request(
        "POST", "token?grant_type=password", json={"email": email, "password": password}
    )


def refresh(refresh_token: str) -> dict:
    return _request(
        "POST", "token?grant_type=refresh_token", json={"refresh_token": refresh_token}
    )


def verify_otp(token_hash: str, token_type: str) -> dict:
    if token_type not in {"signup", "recovery", "email_change"}:
        raise SupabaseAuthError(_MESSAGES["invalid_request"], code="invalid_request")
    return _request(
        "POST", "verify", json={"token_hash": token_hash, "type": token_type}
    )


def recover(email: str) -> dict:
    return _request("POST", "recover", json={"email": email})


def resend_confirmation(email: str) -> dict:
    return _request("POST", "resend", json={"email": email, "type": "signup"})


def update_user(
    access_token: str, *, password: str | None = None, email: str | None = None
) -> dict:
    payload = {key: value for key, value in {"password": password, "email": email}.items() if value}
    if not payload:
        raise SupabaseAuthError(_MESSAGES["invalid_request"], code="invalid_request")
    return _request("PUT", "user", token=access_token, json=payload)


def get_user(access_token: str) -> dict:
    return _request("GET", "user", token=access_token)


def sign_out(access_token: str) -> dict:
    return _request("POST", "logout", token=access_token)


def admin_delete_user(user_id: str) -> dict:
    return _request("DELETE", f"admin/users/{quote(user_id, safe='')}", admin=True)
