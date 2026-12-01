import logging
import uuid
from dataclasses import dataclass

from app.modules.attachments.application.ports import (
    AttachmentRepository,
    AttachmentStorage,
    TransactionLookup,
)
from app.modules.attachments.domain.entities import Attachment
from app.modules.attachments.domain.errors import (
    AttachmentIdInUseError,
    TooManyAttachmentsError,
    TransactionNotFoundError,
)
from app.modules.attachments.domain.rules import (
    normalize_content_type,
    storage_key,
    validate_image,
)
from app.modules.attachments.domain.search import build_search_text
from app.modules.vision.application.analyze_image import WINDOW_SECONDS, quota_key
from app.modules.vision.application.image_types import detect_image_type
from app.modules.vision.application.ports import ImageAnalyzer, RequestCounter
from app.shared.clock import Clock
from app.shared.uow import UnitOfWork

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UploadResult:
    attachment: Attachment
    created: bool  # False si era un reintento de una foto ya guardada


class UploadAttachment:
    """Guarda la foto de un comprobante y la indexa para el buscador (HU26, HU27).

    Indexar es opcional: si Azure falla, no está configurado o se agotó la cuota, la foto se
    guarda igual con `indexed=False`. La cuota de análisis es la misma que usa `vision`. Es
    idempotente por `attachment_id`: reintentar no duplica ni vuelve a gastar cuota.
    """

    def __init__(
        self,
        attachments: AttachmentRepository,
        storage: AttachmentStorage,
        transactions: TransactionLookup,
        analyzer: ImageAnalyzer,
        counter: RequestCounter,
        uow: UnitOfWork,
        clock: Clock,
        *,
        max_bytes: int,
        max_per_transaction: int,
        index_requests_per_hour: int,
    ) -> None:
        self._attachments = attachments
        self._storage = storage
        self._transactions = transactions
        self._analyzer = analyzer
        self._counter = counter
        self._uow = uow
        self._clock = clock
        self._max_bytes = max_bytes
        self._max_per_transaction = max_per_transaction
        self._index_limit = index_requests_per_hour

    async def execute(
        self,
        user_id: uuid.UUID,
        transaction_id: uuid.UUID,
        attachment_id: uuid.UUID,
        data: bytes,
        declared_content_type: str,
    ) -> UploadResult:
        if not await self._transactions.is_active(user_id, transaction_id):
            raise TransactionNotFoundError
        existing = await self._attachments.get(attachment_id)
        if existing is not None:
            if (
                existing.user_id == user_id
                and existing.transaction_id == transaction_id
                and existing.deleted_at is None
            ):
                return UploadResult(existing, created=False)
            raise AttachmentIdInUseError
        content_type = validate_image(
            data,
            normalize_content_type(declared_content_type),
            detect_image_type(data),
            self._max_bytes,
        )
        if (
            await self._attachments.count_active(user_id, transaction_id)
            >= self._max_per_transaction
        ):
            raise TooManyAttachmentsError
        key = storage_key(user_id, attachment_id)
        await self._storage.save(key, data)
        try:
            search_text, indexed = await self._index(user_id, data, content_type)
            attachment = Attachment(
                id=attachment_id,
                user_id=user_id,
                transaction_id=transaction_id,
                content_type=content_type,
                size_bytes=len(data),
                storage_key=key,
                created_at=self._clock.now(),
                search_text=search_text,
                indexed=indexed,
            )
            await self._attachments.add(attachment)
            await self._uow.commit()
        except BaseException:
            await self._storage.delete(key)  # no dejar un archivo huérfano
            raise
        return UploadResult(attachment, created=True)

    async def _index(self, user_id: uuid.UUID, data: bytes, content_type: str) -> tuple[str, bool]:
        try:
            if await self._counter.incr(quota_key(user_id), WINDOW_SECONDS) > self._index_limit:
                return "", False
            analysis = await self._analyzer.analyze(data, content_type)
        except Exception as exc:  # indexar nunca debe tumbar la subida
            logger.warning("No se pudo indexar un comprobante: %s", type(exc).__name__)
            return "", False
        text = build_search_text(
            analysis.ocr_lines, tuple(t.name for t in analysis.tags), analysis.caption
        )
        return text, True
