import logging
from io import BytesIO
from unittest.mock import patch

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from billing.models import Profile
from billing.services.logo_storage import (
    LogoStorageError,
    SupabaseLogoStorage,
    logo_bytes_for_url,
    validate_and_encode_logo,
)
from billing.tests.auth_helpers import authenticated_client


def make_image_bytes(image_format="PNG", size=(32, 32), exif=None):
    image = Image.new("RGB", size, color=(20, 100, 70))
    buffer = BytesIO()
    image.save(buffer, format=image_format, exif=exif or b"")
    return buffer.getvalue()


def upload(name="mark.png", image_format="PNG", content=None):
    if content is None:
        content = make_image_bytes(image_format)
    return SimpleUploadedFile(name, content, content_type="application/octet-stream")


def test_logo_is_verified_and_reencoded_without_exif():
    exif = Image.Exif()
    exif[0x010E] = "private company metadata"
    file = upload("brand.jpg", "JPEG", make_image_bytes("JPEG", exif=exif))

    encoded = validate_and_encode_logo(file)

    assert encoded.content_type == "image/jpeg"
    with Image.open(BytesIO(encoded.content)) as cleaned:
        assert cleaned.getexif() == {}


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("mark.gif", b"anything", "PNG, JPG, JPEG ou WebP"),
        ("mark.png", b"not an image", "image valide"),
        ("mark.png", make_image_bytes("JPEG"), "ne correspond pas"),
        ("mark.png", make_image_bytes("PNG", (2001, 10)), "2000"),
    ],
)
def test_invalid_logo_is_rejected(name, content, message):
    with pytest.raises(LogoStorageError, match=message):
        validate_and_encode_logo(upload(name, content=content))


def test_logo_larger_than_one_megabyte_is_rejected():
    large = SimpleUploadedFile("mark.png", b"x" * (1024 * 1024 + 1))
    with pytest.raises(LogoStorageError, match="1 Mo"):
        validate_and_encode_logo(large)


@pytest.mark.django_db
@override_settings(LOGO_STORAGE_BACKEND="local")
def test_settings_upload_replaces_and_profile_deletion_removes_logo(tmp_path):
    owner = get_user_model().objects.create_user(username="demo")
    profile = Profile.objects.create(user=owner)
    client = authenticated_client(owner)
    url = reverse("settings")

    with override_settings(MEDIA_ROOT=tmp_path):
        first = client.post(url, {"logo": upload()})
        assert first.status_code == 302
        profile.refresh_from_db()
        first_path = tmp_path / profile.logo_url.removeprefix("/media/")
        assert first_path.is_file()

        second = client.post(url, {"logo": upload("mark.webp", "WEBP")})
        assert second.status_code == 302
        profile.refresh_from_db()
        second_path = tmp_path / profile.logo_url.removeprefix("/media/")
        assert second_path.is_file()
        assert not first_path.exists()

        profile.delete()
        assert not second_path.exists()


@pytest.mark.django_db
@override_settings(LOGO_STORAGE_BACKEND="local")
def test_settings_shows_validation_error_without_server_error():
    owner = get_user_model().objects.create_user(username="bad-logo-owner")
    Profile.objects.create(user=owner)
    response = authenticated_client(owner).post(
        reverse("settings"), {"logo": upload("fake.png", content=b"text renamed to png")}
    )

    assert response.status_code == 200
    assert "image valide" in response.content.decode()


def test_supabase_storage_upload_uses_private_server_key_and_random_path(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "server-only-test-key")
    response = httpx.Response(200)

    with patch("billing.services.logo_storage.httpx.request", return_value=response) as request:
        storage = SupabaseLogoStorage()
        url = storage.save("17/random-id.png", b"clean image", "image/png")

    assert url.endswith("/storage/v1/object/public/logos/17/random-id.png")
    assert request.call_args.args[0] == "POST"
    assert request.call_args.kwargs["headers"]["Authorization"].endswith("server-only-test-key")
    assert request.call_args.kwargs["headers"]["x-upsert"] == "false"
    assert request.call_args.kwargs["headers"]["Cache-Control"] == "max-age=0"


def test_setup_storage_creates_public_restricted_bucket(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "server-only-test-key")
    responses = [
        httpx.Response(400, json={"code": "NoSuchBucket"}),
        httpx.Response(201),
    ]

    with patch("billing.services.logo_storage.httpx.request", side_effect=responses) as request:
        result = SupabaseLogoStorage().setup_bucket()

    assert result == "created"
    body = request.call_args.kwargs["json"]
    assert body["id"] == "logos"
    assert body["public"] is True
    assert body["file_size_limit"] == 1024 * 1024
    assert set(body["allowed_mime_types"]) == {"image/png", "image/jpeg", "image/webp"}


def test_setup_storage_updates_existing_bucket(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "server-only-test-key")
    responses = [httpx.Response(200), httpx.Response(200)]

    with patch("billing.services.logo_storage.httpx.request", side_effect=responses) as request:
        result = SupabaseLogoStorage().setup_bucket()

    assert result == "updated"
    assert request.call_args.args[0] == "PUT"
    assert request.call_args.kwargs["json"]["public"] is True


def test_pdf_logo_download_failure_falls_back_without_logging_key(monkeypatch, caplog):
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "never-log-this-key")
    request = httpx.Request(
        "GET", "https://storage.example.test/storage/v1/object/public/logos/17/logo.png"
    )
    caplog.set_level(logging.WARNING, logger="billing.services.logo_storage")

    with override_settings(LOGO_STORAGE_BACKEND="supabase"):
        with patch(
            "billing.services.logo_storage.httpx.get",
            side_effect=httpx.ConnectError("network down", request=request),
        ):
            assert (
                logo_bytes_for_url(
                    "https://storage.example.test/storage/v1/object/public/logos/17/logo.png"
                )
                is None
            )

    assert "never-log-this-key" not in caplog.text


@pytest.mark.django_db
def test_supabase_storage_error_is_shown_without_server_error(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "server-only-test-key")
    with override_settings(LOGO_STORAGE_BACKEND="supabase"):
        with patch.object(
            SupabaseLogoStorage,
            "save",
            side_effect=LogoStorageError("Le stockage du logo est momentanément indisponible."),
        ):
            owner = get_user_model().objects.create_user(username="storage-error-owner")
            Profile.objects.create(user=owner)
            response = authenticated_client(owner).post(reverse("settings"), {"logo": upload()})

    assert response.status_code == 200
    assert "momentanément indisponible" in response.content.decode()


@pytest.mark.django_db
@override_settings(LOGO_STORAGE_BACKEND="local")
def test_uploaded_logo_is_scoped_to_current_demo_profile(tmp_path):
    owner = get_user_model().objects.create_user(username="demo")
    Profile.objects.create(user=owner)
    with override_settings(MEDIA_ROOT=tmp_path):
        response = authenticated_client(owner).post(reverse("settings"), {"logo": upload()})
        assert response.status_code == 302
        demo = get_user_model().objects.get(username="demo")
        demo.profile.refresh_from_db()
        assert demo.profile.logo_url.startswith(f"/media/logos/{demo.profile.pk}/")
