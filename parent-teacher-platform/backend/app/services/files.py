import hashlib
import io
import secrets
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings
from app.services.errors import DomainError, NotFound

Image.MAX_IMAGE_PIXELS = 30_000_000


def _root() -> Path:
    p = Path(get_settings().upload_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _check_size(data: bytes) -> None:
    limit = get_settings().max_upload_mb
    if not data:
        raise DomainError("The file is empty")
    if len(data) > limit * 1024 * 1024:
        raise DomainError(f"File is larger than {limit} MB")


def save_image(data: bytes) -> tuple[str, str]:
    """Validate and re-encode (drops EXIF/GPS and hidden payloads). Returns (name, sha256 of upload)."""
    _check_size(data)
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in {"JPEG", "PNG", "WEBP"}:
            raise DomainError("Only JPG, PNG or WEBP images are allowed")
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise DomainError("That file is not a valid image")
    name = secrets.token_hex(20) + ".jpg"
    img.save(_root() / name, "JPEG", quality=88)
    return name, hashlib.sha256(data).hexdigest()


def save_document(data: bytes) -> str:
    _check_size(data)
    if data.startswith(b"%PDF-"):
        name = secrets.token_hex(20) + ".pdf"
        (_root() / name).write_bytes(data)
        return name
    return save_image(data)[0]


def path_of(name: str) -> Path:
    p = (_root() / name).resolve()
    if p.parent != _root() or not p.is_file():
        raise NotFound("File not found")
    return p
