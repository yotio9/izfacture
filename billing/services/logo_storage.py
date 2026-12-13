import logging
import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from uuid import uuid4

import httpx
from django.conf import settings
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

MAX_LOGO_BYTES = 1024 * 1024
MAX_LOGO_DIMENSION = 2000
ALLOWED_FORMATS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
}
FORMAT_EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
FORMAT_MIME_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}


class LogoStorageError(Exception):
    """A user-safe error while validating or storing a company logo."""


@dataclass(frozen=True)
class EncodedLogo:
    content: bytes
    extension: str
    content_type: str


def validate_and_encode_logo(uploaded_file):
    extension = Path(uploaded_file.name).suffix.lower()
    expected_format = ALLOWED_FORMATS.get(extension)
    if not expected_format:
        raise LogoStorageError("Choisissez un logo au format PNG, JPG, JPEG ou WebP.")
    if uploaded_file.size > MAX_LOGO_BYTES:
        raise LogoStorageError("Le logo doit peser 1 Mo ou moins.")

    try:
        source = uploaded_file.read(MAX_LOGO_BYTES + 1)
        uploaded_file.seek(0)
        if len(source) > MAX_LOGO_BYTES:
            raise LogoStorageError("Le logo doit peser 1 Mo ou moins.")
        with Image.open(BytesIO(source)) as probe:
            actual_format = probe.format
            width, height = probe.size
            probe.verify()
        if actual_format != expected_format:
            raise LogoStorageError("Le contenu du fichier ne correspond pas à son extension.")
        if width < 1 or height < 1 or width > MAX_LOGO_DIMENSION or height > MAX_LOGO_DIMENSION:
            raise LogoStorageError("Les dimensions du logo ne doivent pas dépasser 2000 × 2000 px.")
        with Image.open(BytesIO(source)) as image:
            image.load()
            if actual_format == "JPEG" and image.mode not in ("L", "RGB"):
                image = image.convert("RGB")
            output = BytesIO()
            save_options = {"optimize": True}
            if actual_format == "WEBP":
                save_options = {"quality": 90, "method": 4}
            image.save(output, format=actual_format, **save_options)
    except LogoStorageError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise LogoStorageError("Ce fichier n’est pas une image valide.") from error

    encoded = output.getvalue()
    if len(encoded) > MAX_LOGO_BYTES:
        raise LogoStorageError("Le logo optimisé dépasse la limite de 1 Mo.")
    return EncodedLogo(
        content=encoded,
        extension=FORMAT_EXTENSIONS[actual_format],
        content_type=FORMAT_MIME_TYPES[actual_format],
    )


class LogoStorage:
    def save(self, object_path, content, content_type):
        raise NotImplementedError

    def delete_url(self, url):
        raise NotImplementedError

    def read_url(self, url):
        raise NotImplementedError


class LocalLogoStorage(LogoStorage):
    def save(self, object_path, content, content_type):
        del content_type
        root = Path(settings.MEDIA_ROOT).resolve()
        target = (root / "logos" / object_path).resolve()
        target.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return f"{settings.MEDIA_URL.rstrip('/')}/logos/{object_path}"

    def delete_url(self, url):
        path = unquote(urlsplit(url).path)
        media_prefix = settings.MEDIA_URL
        if not path.startswith(media_prefix):
            return
        root = Path(settings.MEDIA_ROOT).resolve()
        target = (root / path[len(media_prefix) :]).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return
        if target.is_file():
            target.unlink()

    def read_url(self, url):
        path = unquote(urlsplit(url).path)
        if not path.startswith(settings.MEDIA_URL):
            raise LogoStorageError("Le logo local est introuvable.")
        root = Path(settings.MEDIA_ROOT).resolve()
        target = (root / path[len(settings.MEDIA_URL) :]).resolve()
        try:
            target.relative_to(root)
        except ValueError as error:
            raise LogoStorageError("Le chemin du logo est invalide.") from error
        return target.read_bytes()


class SupabaseLogoStorage(LogoStorage):
    bucket = "logos"

    def __init__(self):
        self.base_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
        self.api_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        self.timeout = getattr(settings, "SUPABASE_STORAGE_TIMEOUT", 5.0)
        if not self.base_url:
            raise LogoStorageError("Le stockage des logos n’est pas configuré (SUPABASE_URL).")
        if not self.api_key:
            raise LogoStorageError(
                "Le stockage des logos n’est pas configuré (SUPABASE_SERVICE_ROLE_KEY)."
            )

    def _request(self, method, path, *, allowed_statuses=(200,), **kwargs):
        headers = {
            "apikey": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            **kwargs.pop("headers", {}),
        }
        try:
            response = httpx.request(
                method,
                f"{self.base_url}/storage/v1{path}",
                headers=headers,
                timeout=self.timeout,
                **kwargs,
            )
        except httpx.RequestError as error:
            logger.warning("Supabase Storage %s failed (network error).", method)
            raise LogoStorageError("Le stockage du logo est momentanément indisponible.") from error
        if response.status_code not in allowed_statuses:
            logger.warning("Supabase Storage %s failed (HTTP %s).", method, response.status_code)
            raise LogoStorageError("Le logo n’a pas pu être traité. Réessayez dans un instant.")
        return response

    def save(self, object_path, content, content_type):
        encoded_path = quote(object_path, safe="/")
        self._request(
            "POST",
            f"/object/{self.bucket}/{encoded_path}",
            allowed_statuses=(200, 201),
            content=content,
            headers={
                "Content-Type": content_type,
                "Cache-Control": "max-age=0",
                "x-upsert": "false",
            },
        )
        return f"{self.base_url}/storage/v1/object/public/{self.bucket}/{encoded_path}"

    def delete_url(self, url):
        prefix = f"/storage/v1/object/public/{self.bucket}/"
        path = unquote(urlsplit(url).path)
        if not path.startswith(prefix):
            return
        object_path = path[len(prefix) :]
        self._request(
            "DELETE",
            f"/object/{self.bucket}",
            allowed_statuses=(200, 204),
            json={"prefixes": [object_path]},
        )

    def read_url(self, url):
        if not url.startswith(f"{self.base_url}/storage/v1/object/public/{self.bucket}/"):
            raise LogoStorageError("L’adresse publique du logo est invalide.")
        try:
            response = httpx.get(url, timeout=self.timeout)
        except httpx.RequestError as error:
            logger.warning("Supabase Storage logo download failed (network error).")
            raise LogoStorageError("Le logo distant est momentanément indisponible.") from error
        if response.status_code != 200:
            logger.warning("Supabase Storage logo download failed (HTTP %s).", response.status_code)
            raise LogoStorageError("Le logo distant est momentanément indisponible.")
        return response.content

    def setup_bucket(self):
        response = self._request("GET", f"/bucket/{self.bucket}", allowed_statuses=(200, 400, 404))
        missing = response.status_code == 404
        if response.status_code == 400:
            try:
                missing = response.json().get("code") == "NoSuchBucket"
            except (ValueError, AttributeError):
                missing = False
            if not missing:
                logger.warning("Supabase Storage bucket lookup failed (HTTP 400).")
                raise LogoStorageError(
                    "Le bucket de logos n’a pas pu être vérifié. Réessayez dans un instant."
                )
        options = {
            "public": True,
            "file_size_limit": MAX_LOGO_BYTES,
            "allowed_mime_types": list(FORMAT_MIME_TYPES.values()),
        }
        if missing:
            self._request(
                "POST",
                "/bucket",
                allowed_statuses=(200, 201),
                json={"id": self.bucket, "name": self.bucket, **options},
            )
            return "created"
        self._request(
            "PUT",
            f"/bucket/{self.bucket}",
            allowed_statuses=(200, 201),
            json=options,
        )
        return "updated"


def get_logo_storage():
    backend = getattr(settings, "LOGO_STORAGE_BACKEND", "local")
    if backend == "local":
        return LocalLogoStorage()
    if backend == "supabase":
        return SupabaseLogoStorage()
    raise LogoStorageError("Le mode de stockage des logos est inconnu.")


def store_profile_logo(profile, uploaded_file):
    logo = validate_and_encode_logo(uploaded_file)
    object_path = f"{profile.pk}/{uuid4()}.{logo.extension}"
    storage = get_logo_storage()
    old_url = profile.logo_url
    new_url = storage.save(object_path, logo.content, logo.content_type)
    profile.logo_url = new_url
    try:
        profile.save(update_fields=["logo_url"])
    except Exception:
        try:
            storage.delete_url(new_url)
        except LogoStorageError:
            logger.warning("Unable to roll back a newly uploaded company logo.")
        raise
    if old_url:
        try:
            storage.delete_url(old_url)
        except (LogoStorageError, OSError):
            logger.warning("Unable to remove a replaced company logo.")
    return new_url


def delete_profile_logo(profile):
    if not profile.logo_url:
        return
    try:
        get_logo_storage().delete_url(profile.logo_url)
    except (LogoStorageError, OSError):
        logger.warning("Unable to remove company logo during profile deletion.")


def logo_bytes_for_url(url):
    if not url:
        return None
    try:
        return get_logo_storage().read_url(url)
    except (LogoStorageError, OSError):
        logger.warning("Unable to load company logo for invoice PDF; continuing without it.")
        return None
