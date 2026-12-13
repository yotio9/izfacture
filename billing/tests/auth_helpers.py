import time
import uuid

import jwt
from django.contrib.auth import get_user_model
from django.test import Client

from billing.models import Profile


def authenticated_client(user=None):
    """Build a test browser with a valid local Supabase-style cookie."""
    if user is None:
        user, _ = get_user_model().objects.get_or_create(username="demo")
    profile, _ = Profile.objects.get_or_create(user=user)
    if not profile.company_name:
        profile.company_name = "Kora Studio"
    if not profile.supabase_user_id:
        profile.supabase_user_id = uuid.uuid5(uuid.NAMESPACE_URL, f"test:{user.pk}")
        profile.email = user.email or "demo@example.test"
        profile.save(update_fields=["supabase_user_id", "email", "company_name"])
    elif profile.company_name == "Kora Studio":
        profile.save(update_fields=["company_name"])
    email = profile.email or user.email or "demo@example.test"
    token = jwt.encode(
        {
            "sub": str(profile.supabase_user_id),
            "email": email,
            "aud": "authenticated",
            "iss": "https://project.supabase.co/auth/v1",
            "exp": int(time.time()) + 3600,
        },
        "test-only-secret-with-more-than-32-bytes",
        algorithm="HS256",
    )
    client = Client()
    client.cookies["sb_access"] = token
    return client
