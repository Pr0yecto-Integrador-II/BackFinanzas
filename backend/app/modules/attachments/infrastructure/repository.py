import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.attachments.domain.entities import Attachment, SearchHit
from app.modules.attachments.domain.search import SearchQuery
from app.modules.attachments.infrastructure.models import AttachmentModel


def _to_entity(row: AttachmentModel) -> Attachment:
    return Attachment(
        id=row.id,
        user_id=row.user_id,
        transaction_id=row.transaction_id,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        storage_key=row.storage_key,
        created_at=row.created_at,
        thumb_key=row.thumb_key,
        search_text=row.search_text,
        indexed=row.indexed,
        deleted_at=row.deleted_at,
    )


class SqlAttachmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, attachment_id: uuid.UUID) -> Attachment | None:
        row = await self._s.get(AttachmentModel, attachment_id, populate_existing=True)
        return _to_entity(row) if row else None

    async def add(self, attachment: Attachment) -> None:
        self._s.add(
            AttachmentModel(
                id=attachment.id,
                user_id=attachment.user_id,
                transaction_id=attachment.transaction_id,
                content_type=attachment.content_type,
                size_bytes=attachment.size_bytes,
                storage_key=attachment.storage_key,
                thumb_key=attachment.thumb_key,
                search_text=attachment.search_text,
                indexed=attachment.indexed,
                created_at=attachment.created_at,
            )
        )
        await self._s.flush()

    async def count_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> int:
        result = await self._s.execute(
            select(func.count())
            .select_from(AttachmentModel)
            .where(*_active(user_id, transaction_id))
        )
        return int(result.scalar_one())

    async def list_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> list[Attachment]:
        result = await self._s.execute(
            select(AttachmentModel)
            .where(*_active(user_id, transaction_id))
            .order_by(AttachmentModel.created_at, AttachmentModel.id)
        )
        return [_to_entity(r) for r in result.scalars()]

    async def set_thumbnail(self, attachment_id: uuid.UUID, thumb_key: str) -> None:
        await self._s.execute(
            update(AttachmentModel)
            .where(AttachmentModel.id == attachment_id)
            .values(thumb_key=thumb_key)
        )

    async def mark_deleted(self, attachment_id: uuid.UUID, at: datetime) -> None:
        await self._s.execute(
            update(AttachmentModel).where(AttachmentModel.id == attachment_id).values(deleted_at=at)
        )

    async def search(self, user_id: uuid.UUID, query: SearchQuery, limit: int) -> list[SearchHit]:
        # Y entre palabras, O entre las variantes de cada palabra. Las palabras ya vienen
        # normalizadas (solo letras y dígitos); `contains(autoescape)` evita comodines igualmente.
        matches = [
            or_(*(AttachmentModel.search_text.icontains(v, autoescape=True) for v in group))
            for group in query.groups
        ]
        result = await self._s.execute(
            select(AttachmentModel.id, AttachmentModel.transaction_id)
            .where(AttachmentModel.user_id == user_id, AttachmentModel.deleted_at.is_(None))
            .where(and_(*matches))
            .order_by(AttachmentModel.created_at.desc(), AttachmentModel.id)
            .limit(limit)
        )
        return [SearchHit(attachment_id=r.id, transaction_id=r.transaction_id) for r in result]


def _active(user_id: uuid.UUID, transaction_id: uuid.UUID) -> tuple[ColumnElement[bool], ...]:
    return (
        AttachmentModel.user_id == user_id,
        AttachmentModel.transaction_id == transaction_id,
        AttachmentModel.deleted_at.is_(None),
    )
