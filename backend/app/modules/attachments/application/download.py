import uuid

from app.modules.attachments.application.access import get_owned
from app.modules.attachments.application.ports import AttachmentRepository, AttachmentStorage
from app.modules.attachments.domain.entities import FileContent
from app.modules.attachments.domain.errors import AttachmentNotFoundError
from app.modules.attachments.domain.rules import THUMBNAIL_CONTENT_TYPE


class DownloadAttachment:
    """Los bytes de la foto, solo para su dueño (HU26)."""

    def __init__(self, attachments: AttachmentRepository, storage: AttachmentStorage) -> None:
        self._attachments = attachments
        self._storage = storage

    async def execute(self, user_id: uuid.UUID, attachment_id: uuid.UUID) -> FileContent:
        attachment = await get_owned(self._attachments, user_id, attachment_id)
        data = await self._storage.read(attachment.storage_key)
        return FileContent(data, attachment.content_type)


class DownloadThumbnail:
    """La miniatura de la foto, solo para su dueño. Sin miniatura: 404."""

    def __init__(self, attachments: AttachmentRepository, storage: AttachmentStorage) -> None:
        self._attachments = attachments
        self._storage = storage

    async def execute(self, user_id: uuid.UUID, attachment_id: uuid.UUID) -> FileContent:
        attachment = await get_owned(self._attachments, user_id, attachment_id)
        if attachment.thumb_key is None:
            raise AttachmentNotFoundError
        data = await self._storage.read(attachment.thumb_key)
        return FileContent(data, THUMBNAIL_CONTENT_TYPE)
