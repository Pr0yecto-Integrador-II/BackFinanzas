import uuid

from app.modules.attachments.domain.errors import (
    AttachmentTooLargeError,
    EmptyAttachmentError,
    ThumbnailTooLargeError,
    UnsupportedAttachmentError,
)

ALLOWED_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
THUMBNAIL_CONTENT_TYPE = "image/jpeg"


def normalize_content_type(raw: str) -> str:
    """`image/JPEG; charset=binary` -> `image/jpeg`."""
    return raw.split(";")[0].strip().lower()


def validate_image(data: bytes, declared: str, detected: str | None, max_bytes: int) -> str:
    """Vacía, grande o de tipo falso se rechaza. Devuelve el tipo real.

    `declared` es la cabecera del cliente y `detected` el tipo según los primeros bytes: deben
    coincidir y ser uno de los admitidos (una cabecera de imagen sobre bytes falsos no basta).
    """
    if not data:
        raise EmptyAttachmentError
    if len(data) > max_bytes:
        raise AttachmentTooLargeError
    if detected is None or detected not in ALLOWED_CONTENT_TYPES or detected != declared:
        raise UnsupportedAttachmentError
    return detected


def validate_thumbnail(data: bytes, detected: str | None, max_bytes: int) -> None:
    """La miniatura la genera el navegador: siempre JPEG y pequeña."""
    if not data:
        raise EmptyAttachmentError
    if len(data) > max_bytes:
        raise ThumbnailTooLargeError
    if detected != THUMBNAIL_CONTENT_TYPE:
        raise UnsupportedAttachmentError


def storage_key(user_id: uuid.UUID, attachment_id: uuid.UUID) -> str:
    """Clave del archivo: solo UUIDs generados aquí, nunca el nombre que manda el cliente."""
    return f"{user_id}/{attachment_id}.img"


def thumbnail_key(user_id: uuid.UUID, attachment_id: uuid.UUID) -> str:
    return f"{user_id}/{attachment_id}.thumb"
