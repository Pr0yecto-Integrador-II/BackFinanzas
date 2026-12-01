import uuid

import pytest

from app.modules.attachments.domain.entities import Attachment, FileContent
from app.modules.attachments.domain.errors import (
    AttachmentTooLargeError,
    EmptyAttachmentError,
    ThumbnailTooLargeError,
    UnsupportedAttachmentError,
)
from app.modules.attachments.domain.rules import (
    normalize_content_type,
    storage_key,
    thumbnail_key,
    validate_image,
    validate_thumbnail,
)
from app.shared.errors import NotFoundError
from tests.unit.attachments.fakes import JPEG, THUMB
from tests.unit.auth.fakes import FakeClock

MAX = 100


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("image/JPEG", "image/jpeg"), (" image/png ; charset=binary", "image/png"), ("", "")],
)
def test_normalize_content_type(raw: str, expected: str) -> None:
    assert normalize_content_type(raw) == expected


@pytest.mark.parametrize("kind", ["image/jpeg", "image/png", "image/webp"])
def test_validate_image_acepta_los_tres_tipos(kind: str) -> None:
    assert validate_image(b"x" * MAX, kind, kind, MAX) == kind  # el tope es inclusivo


def test_validate_image_vacia_es_415() -> None:
    with pytest.raises(EmptyAttachmentError) as exc:
        validate_image(b"", "image/jpeg", None, MAX)
    assert exc.value.code == "EMPTY_ATTACHMENT"


def test_validate_image_grande_es_413() -> None:
    with pytest.raises(AttachmentTooLargeError) as exc:
        validate_image(b"x" * (MAX + 1), "image/jpeg", "image/jpeg", MAX)
    assert exc.value.code == "ATTACHMENT_TOO_LARGE"


@pytest.mark.parametrize(
    ("declared", "detected"),
    [
        ("image/jpeg", None),  # bytes falsos con cabecera de imagen
        ("image/jpeg", "image/png"),  # la cabecera miente
        ("image/gif", "image/gif"),  # no admitido aunque coincida
        ("", "image/jpeg"),  # sin cabecera
    ],
)
def test_validate_image_tipo_falso_o_no_admitido_es_415(
    declared: str, detected: str | None
) -> None:
    with pytest.raises(UnsupportedAttachmentError) as exc:
        validate_image(b"x", declared, detected, MAX)
    assert exc.value.code == "UNSUPPORTED_ATTACHMENT"


def test_validate_thumbnail() -> None:
    validate_thumbnail(b"x" * MAX, "image/jpeg", MAX)
    with pytest.raises(EmptyAttachmentError):
        validate_thumbnail(b"", "image/jpeg", MAX)
    with pytest.raises(ThumbnailTooLargeError) as exc:
        validate_thumbnail(b"x" * (MAX + 1), "image/jpeg", MAX)
    assert exc.value.code == "THUMBNAIL_TOO_LARGE"
    for detected in (None, "image/png", "image/webp"):
        with pytest.raises(UnsupportedAttachmentError):
            validate_thumbnail(b"x", detected, MAX)


def test_las_claves_son_solo_uuids() -> None:
    user, att = uuid.UUID(int=1), uuid.UUID(int=2)
    assert storage_key(user, att) == f"{user}/{att}.img"
    assert thumbnail_key(user, att) == f"{user}/{att}.thumb"


def test_los_errores_de_no_encontrado_son_404() -> None:
    from app.modules.attachments.domain.errors import (
        AttachmentFileMissingError,
        AttachmentNotFoundError,
        TransactionNotFoundError,
    )

    assert issubclass(AttachmentNotFoundError, NotFoundError)
    assert AttachmentNotFoundError().code == "ATTACHMENT_NOT_FOUND"
    assert AttachmentFileMissingError().code == "ATTACHMENT_NOT_FOUND"
    assert TransactionNotFoundError().code == "TRANSACTION_NOT_FOUND"


def test_el_repr_no_incluye_texto_ni_claves_ni_bytes() -> None:
    attachment = Attachment(
        id=uuid.UUID(int=1),
        user_id=uuid.UUID(int=2),
        transaction_id=uuid.UUID(int=3),
        content_type="image/jpeg",
        size_bytes=10,
        storage_key="CLAVE-SECRETA",
        created_at=FakeClock().now(),
        search_text="cuenta 123-456 titular",
    )
    shown = repr(attachment)
    assert "123-456" not in shown and "CLAVE-SECRETA" not in shown
    assert shown == f"Attachment(id={attachment.id}, transaction_id={attachment.transaction_id})"
    assert repr(FileContent(JPEG + THUMB, "image/jpeg")) == (
        "FileContent(content_type=image/jpeg, size=" + str(len(JPEG + THUMB)) + ")"
    )
    assert not attachment.has_thumbnail
