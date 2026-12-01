import uuid

from app.modules.transactions.application.ports import TransactionRepository
from app.modules.transactions.domain.entities import Transaction


class GetActiveTransaction:
    """Consulta que `transactions` ofrece a otros módulos: el movimiento activo del usuario."""

    def __init__(self, transactions: TransactionRepository) -> None:
        self._transactions = transactions

    async def execute(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> Transaction | None:
        tx = await self._transactions.get(transaction_id)
        if tx is None or tx.user_id != user_id or tx.deleted_at is not None:
            return None  # ajeno o eliminado: se trata igual que inexistente
        return tx
