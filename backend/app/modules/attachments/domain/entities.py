import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Attachment:
    """Foto de un comprobante adjunta a un movimiento (HU26).

    `search_text` es el texto leído por OCR más las etiquetas, ya normalizado (HU27): es un
    dato sensible, por eso el `repr` no lo incluye.
    """

    id: uuid.UUID
    user_id: uuid.UUID
    transaction_id: uuid.UUID
    content_type: str
    size_bytes: int
    storage_key: str
    created_at: datetime
    thumb_key: str | None = None
    search_text: str = ""
    indexed: bool = False
    deleted_at: datetime | None = None

    @property
    def has_thumbnail(self) -> bool:
        return self.thumb_key is not None

    def __repr__(self) -> str:
        return f"Attachment(id={self.id}, transaction_id={self.transaction_id})"


@dataclass(frozen=True)
class SearchHit:
    attachment_id: uuid.UUID
    transaction_id: uuid.UUID


@dataclass(frozen=True)
class FileContent:
    """Bytes de una foto o miniatura listos para entregar al dueño."""

    data: bytes
    content_type: str

    def __repr__(self) -> str:
        return f"FileContent(content_type={self.content_type}, size={len(self.data)})"
