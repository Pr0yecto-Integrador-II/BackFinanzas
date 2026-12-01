import uuid
from collections.abc import Sequence

from app.modules.transactions.application.ports import (
    TransactionDeletedHook,
    TransactionRepository,
)
from app.shared.clock import Clock


class DeleteTransaction:
    """Eliminación lógica (HU07). Idempotente: inexistente, ajeno o ya eliminado no hace nada.

    No confirma la transacción. Borrar una ocurrencia recurrente no afecta a su regla. Al
    eliminar de verdad avisa a `on_deleted` (HU26: sus comprobantes se borran con él).
    """

    def __init__(
        self,
        transactions: TransactionRepository,
        clock: Clock,
        on_deleted: Sequence[TransactionDeletedHook] = (),
    ) -> None:
        self._transactions = transactions
        self._clock = clock
        self._on_deleted = on_deleted

    async def execute(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> None:
        tx = await self._transactions.get(transaction_id)
        if tx is None or tx.user_id != user_id or tx.deleted_at is not None:
            return
        await self._transactions.mark_deleted(transaction_id, self._clock.now())
        for hook in self._on_deleted:
            await hook.execute(user_id, transaction_id)
