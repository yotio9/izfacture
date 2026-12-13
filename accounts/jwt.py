"""Local verification of Supabase access tokens."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass

import jwt
from django.conf import settings
from jwt import InvalidTokenError, PyJWKClient


class InvalidSupabaseToken(Exception):
    """A token cannot be trusted as a Supabase authenticated user."""


class ExpiredSupabaseToken(InvalidSupabaseToken):
    """A correctly signed access token has expired and may be refreshed."""


@dataclass(frozen=True)
class SupabaseClaims:
    sub: uuid.UUID
    email: str
    exp: int


_jwks_clients: dict[str, PyJWKClient] = {}


def _issuer() -> str:
    configured_url = getattr(settings, "SUPABASE_URL", None)
    url = (configured_url or os.environ.get("SUPABASE_URL", "")).strip().rstrip("/")
    if not url:
        raise InvalidSupabaseToken("Supabase URL is not configured")
    return f"{url}/auth/v1"


def _jwks_client(issuer: str) -> PyJWKClient:
    if issuer not in _jwks_clients:
        _jwks_clients[issuer] = PyJWKClient(
            f"{issuer}/.well-known/jwks.json", cache_keys=True, lifespan=300, timeout=5
        )
    return _jwks_clients[issuer]


def verify_access_token(token: str) -> SupabaseClaims:
    """Verify signature and required claims using an explicitly pinned algorithm."""
    try:
        issuer = _issuer()
        configured_secret = getattr(settings, "SUPABASE_JWT_SECRET", None)
        symmetric_secret = (
            configured_secret or os.environ.get("SUPABASE_JWT_SECRET", "")
        ).strip()
        if symmetric_secret:
            algorithm = "HS256"
            header = jwt.get_unverified_header(token)
            if header.get("alg") != algorithm:
                raise InvalidTokenError("Unexpected signing algorithm")
            signing_key = symmetric_secret
        else:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm not in {"ES256", "RS256"}:
                raise InvalidTokenError("Unexpected signing algorithm")
            signing_key = _jwks_client(issuer).get_signing_key_from_jwt(token).key

        claims = jwt.decode(
            token,
            signing_key,
            algorithms=[algorithm],
            audience="authenticated",
            issuer=issuer,
            leeway=10,
            options={"require": ["exp", "iss", "aud", "sub", "email"]},
        )
        if claims.get("aud") != "authenticated":
            raise InvalidTokenError("Unexpected audience")
        subject = uuid.UUID(str(claims["sub"]))
        email = claims["email"]
        if not isinstance(email, str) or not email.strip():
            raise InvalidTokenError("Missing email")
        return SupabaseClaims(sub=subject, email=email, exp=int(claims["exp"]))
    except jwt.ExpiredSignatureError as exc:
        raise ExpiredSupabaseToken("Expired Supabase access token") from exc
    except (InvalidTokenError, jwt.PyJWKClientError, KeyError, TypeError, ValueError) as exc:
        raise InvalidSupabaseToken("Invalid Supabase access token") from exc
