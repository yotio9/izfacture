import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from accounts import jwt as supabase_jwt


@pytest.fixture
def token_setup(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.setattr(supabase_jwt.settings, "SUPABASE_JWT_SECRET", "")
    key = ec.generate_private_key(ec.SECP256R1())
    kid = "local-test-key"
    public_jwk = jwt.algorithms.ECAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public_jwk.update(kid=kid, alg="ES256", use="sig")

    class Keys:
        refreshed = False

        def get_signing_key_from_jwt(self, token):
            header = jwt.get_unverified_header(token)
            if header.get("kid") != kid:
                self.refreshed = True
                raise jwt.PyJWKClientError("unknown kid")
            return type("SigningKey", (), {"key": key.public_key()})()

    keys = Keys()
    monkeypatch.setattr(supabase_jwt, "_jwks_client", lambda issuer: keys)
    def make(**updates):
        claims = {
            "sub": str(uuid.uuid4()),
            "email": "owner@example.test",
            "aud": "authenticated",
            "iss": "https://project.supabase.co/auth/v1",
            "exp": int(time.time()) + 60,
        }
        claims.update(updates)
        return jwt.encode(claims, key, algorithm="ES256", headers={"kid": kid})

    return key, make, keys


def test_valid_es256_token_returns_minimal_claims(token_setup):
    _, make, _ = token_setup
    claims = supabase_jwt.verify_access_token(make())
    assert claims.email == "owner@example.test"
    assert isinstance(claims.sub, uuid.UUID)


@pytest.mark.parametrize(
    "updates",
    [
        {"exp": int(time.time()) - 60},
        {"aud": "anon"},
        {"iss": "https://evil.test/auth/v1"},
        {"sub": "not-a-uuid"},
        {"sub": None},
        {"email": ""},
    ],
)
def test_invalid_claims_are_rejected(token_setup, updates):
    _, make, _ = token_setup
    with pytest.raises(supabase_jwt.InvalidSupabaseToken):
        supabase_jwt.verify_access_token(make(**updates))


def test_none_algorithm_is_rejected(token_setup):
    _, make, _ = token_setup
    token = make()
    _, payload, _ = token.split(".")
    # Force an alg=none header while retaining otherwise valid claims.
    import base64
    import json

    none_header = (
        base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).decode().rstrip("=")
    )
    with pytest.raises(supabase_jwt.InvalidSupabaseToken):
        supabase_jwt.verify_access_token(f"{none_header}.{payload}.")


def test_signature_from_another_key_is_rejected(token_setup):
    _, make, _ = token_setup
    token = make()
    other = ec.generate_private_key(ec.SECP256R1())
    forged = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}),
        other,
        algorithm="ES256",
        headers={"kid": "local-test-key"},
    )
    with pytest.raises(supabase_jwt.InvalidSupabaseToken):
        supabase_jwt.verify_access_token(forged)


def test_hs256_is_refused_when_using_jwks(token_setup):
    key, _, _ = token_setup
    with pytest.raises(supabase_jwt.InvalidSupabaseToken):
        supabase_jwt.verify_access_token(jwt.encode({"sub": "x"}, str(key), algorithm="HS256"))


def test_hs256_requires_explicit_symmetric_secret(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "local-secret-with-at-least-32-bytes")
    monkeypatch.setattr(
        supabase_jwt.settings,
        "SUPABASE_JWT_SECRET",
        "local-secret-with-at-least-32-bytes",
    )
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "email": "owner@example.test",
            "aud": "authenticated",
            "iss": "https://project.supabase.co/auth/v1",
            "exp": int(time.time()) + 60,
        },
        "local-secret-with-at-least-32-bytes",
        algorithm="HS256",
    )
    assert supabase_jwt.verify_access_token(token).email == "owner@example.test"
