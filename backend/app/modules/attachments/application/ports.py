import uuid
from datetime import datetime
from typing import Protocol

from app.modules.attachments.domain.entities import Attachment, SearchHit
from app.modules.attachments.domain.search import SearchQuery


class AttachmentRepository(Protocol):
    async def get(self, attachment_id: uuid.UUID) -> Attachment | None:
        """Busca por id sin filtrar por usuario (incluye eliminados); el caso de uso decide."""

    async def add(self, attachment: Attachment) -> None: ...

    async def count_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> int: ...

    async def list_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> list[Attachment]:
        """Las fotos vigentes del movimiento, de la más antigua a la más nueva."""

    async def set_thumbnail(self, attachment_id: uuid.UUID, thumb_key: str) -> None: ...

    async def mark_deleted(self, attachment_id: uuid.UUID, at: datetime) -> None: ...

    async def search(self, user_id: uuid.UUID, query: SearchQuery, limit: int) -> list[SearchHit]:
        """Fotos vigentes del usuario que coinciden, de la más reciente a la más antigua."""


class AttachmentStorage(Protocol):
    async def save(self, key: str, data: bytes) -> None:
        """Guarda (o reemplaza) el archivo. Clave insegura: lanza `InvalidStorageKeyError`."""

    async def read(self, key: str) -> bytes:
        """Lanza `AttachmentFileMissingError` si el archivo no existe."""

    async def delete(self, key: str) -> None:
        """Elimina el archivo de verdad. Idempotente: si no existe, no hace nada."""


class TransactionLookup(Protocol):
    async def is_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> bool:
        """True si el movimiento es del usuario y no está eliminado."""
