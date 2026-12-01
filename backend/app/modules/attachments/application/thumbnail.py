import dataclasses
import uuid

from app.modules.attachments.application.access import get_owned
from app.modules.attachments.application.ports import AttachmentRepository, AttachmentStorage
from app.modules.attachments.domain.entities import Attachment
from app.modules.attachments.domain.rules import thumbnail_key, validate_thumbnail
from app.modules.vision.application.image_types import detect_image_type
from app.shared.uow import UnitOfWork


class UploadThumbnail:
    """Guarda la miniatura que generó el navegador (HU26). Subirla de nuevo la reemplaza."""

    def __init__(
        self,
        attachments: AttachmentRepository,
        storage: AttachmentStorage,
        uow: UnitOfWork,
        max_bytes: int,
    ) -> None:
        self._attachments = attachments
        self._storage = storage
        self._uow = uow
        self._max_bytes = max_bytes

    async def execute(
        self, user_id: uuid.UUID, attachment_id: uuid.UUID, data: bytes
    ) -> Attachment:
        attachment = await get_owned(self._attachments, user_id, attachment_id)
        validate_thumbnail(data, detect_image_type(data), self._max_bytes)
        key = thumbnail_key(user_id, attachment_id)
        await self._storage.save(key, data)
        await self._attachments.set_thumbnail(attachment_id, key)
        await self._uow.commit()
        return dataclasses.replace(attachment, thumb_key=key)
