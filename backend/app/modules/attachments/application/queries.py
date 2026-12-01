import uuid

from app.modules.attachments.application.ports import AttachmentRepository, TransactionLookup
from app.modules.attachments.domain.entities import Attachment, SearchHit
from app.modules.attachments.domain.errors import TransactionNotFoundError
from app.modules.attachments.domain.search import SEARCH_LIMIT, parse_search_query


class ListAttachments:
    """Las fotos de un movimiento propio (HU26)."""

    def __init__(self, attachments: AttachmentRepository, transactions: TransactionLookup) -> None:
        self._attachments = attachments
        self._transactions = transactions

    async def execute(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> list[Attachment]:
        if not await self._transactions.is_active(user_id, transaction_id):
            raise TransactionNotFoundError
        return await self._attachments.list_active(user_id, transaction_id)


class SearchAttachments:
    """Busca comprobantes por texto leído y etiquetas (HU27). Solo las fotos del usuario."""

    def __init__(self, attachments: AttachmentRepository) -> None:
        self._attachments = attachments

    async def execute(self, user_id: uuid.UUID, raw_query: str) -> list[SearchHit]:
        return await self._attachments.search(user_id, parse_search_query(raw_query), SEARCH_LIMIT)
