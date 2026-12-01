import uuid

from app.modules.transactions.application.get_active import GetActiveTransaction


class TransactionsLookup:
    """Adapta la consulta que ofrece `transactions` al puerto de `attachments`."""

    def __init__(self, get_active: GetActiveTransaction) -> None:
        self._get_active = get_active

    async def is_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> bool:
        return await self._get_active.execute(user_id, transaction_id) is not None
