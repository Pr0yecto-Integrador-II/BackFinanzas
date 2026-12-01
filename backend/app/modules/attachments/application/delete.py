import uuid

from app.modules.attachments.application.access import purge_files
from app.modules.attachments.application.ports import AttachmentRepository, AttachmentStorage
from app.modules.attachments.domain.errors import AttachmentNotFoundError
from app.shared.clock import Clock
from app.shared.uow import UnitOfWork


class DeleteAttachment:
    """Borra una foto: elimina el archivo y su miniatura y marca la fila (HU26).

    Primero los archivos y después la fila: si algo falla, reintentar sigue funcionando.
    Idempotente para el dueño; ajena o inexistente es 404.
    """

    def __init__(
        self,
        attachments: AttachmentRepository,
        storage: AttachmentStorage,
        uow: UnitOfWork,
        clock: Clock,
    ) -> None:
        self._attachments = attachments
        self._storage = storage
        self._uow = uow
        self._clock = clock

    async def execute(self, user_id: uuid.UUID, attachment_id: uuid.UUID) -> None:
        attachment = await self._attachments.get(attachment_id)
        if attachment is None or attachment.user_id != user_id:
            raise AttachmentNotFoundError
        if attachment.deleted_at is not None:
            return
        await purge_files(self._storage, attachment)
        await self._attachments.mark_deleted(attachment_id, self._clock.now())
        await self._uow.commit()


class DeleteTransactionAttachments:
    """Borra las fotos de un movimiento eliminado (HU26: la foto no sobrevive al movimiento).

    Lo llama `transactions` (vía la composición) dentro de su misma transacción: no confirma.
    """

    def __init__(
        self, attachments: AttachmentRepository, storage: AttachmentStorage, clock: Clock
    ) -> None:
        self._attachments = attachments
        self._storage = storage
        self._clock = clock

    async def execute(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> None:
        for attachment in await self._attachments.list_active(user_id, transaction_id):
            await purge_files(self._storage, attachment)
            await self._attachments.mark_deleted(attachment.id, self._clock.now())
