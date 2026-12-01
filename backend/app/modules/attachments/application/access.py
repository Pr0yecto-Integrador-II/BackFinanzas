import uuid

from app.modules.attachments.application.ports import AttachmentRepository, AttachmentStorage
from app.modules.attachments.domain.entities import Attachment
from app.modules.attachments.domain.errors import AttachmentNotFoundError


async def get_owned(
    attachments: AttachmentRepository, user_id: uuid.UUID, attachment_id: uuid.UUID
) -> Attachment:
    """La foto vigente del usuario. Ajena, inexistente o eliminada: siempre 404, nunca 403."""
    attachment = await attachments.get(attachment_id)
    if attachment is None or attachment.user_id != user_id or attachment.deleted_at is not None:
        raise AttachmentNotFoundError
    return attachment


async def purge_files(storage: AttachmentStorage, attachment: Attachment) -> None:
    """Elimina del almacén la foto y su miniatura."""
    await storage.delete(attachment.storage_key)
    if attachment.thumb_key is not None:
        await storage.delete(attachment.thumb_key)
