import uuid
from datetime import UTC, date, datetime
from pathlib import Path

import pytest_asyncio

from app import composition
from app.config import Settings
from app.modules.transactions.application.upsert import UpsertTransactionInput
from tests.integration.conftest import Db


class TxApi:
    """Los casos de uso de movimientos ya conectados a la base real."""

    def __init__(self, db: Db, settings: Settings) -> None:
        self.db = db
        self.upsert = composition.upsert_transaction(db.s, db.clock)
        self.delete = composition.delete_transaction(db.s, db.clock, settings)

    @staticmethod
    def input(category: uuid.UUID, **over: object) -> UpsertTransactionInput:
        base: dict[str, object] = {
            "id": uuid.uuid4(),
            "type": "expense",
            "amount_minor": 2_500_000,
            "category_id": category,
            "occurred_on": date(2026, 10, 12),
            "created_at": datetime(2026, 10, 12, 9, 0, tzinfo=UTC),
        }
        return UpsertTransactionInput(**{**base, **over})  # type: ignore[arg-type]


@pytest_asyncio.fixture
async def api(db: Db, tmp_path: Path) -> TxApi:
    return TxApi(db, Settings(jwt_secret="x" * 32, attachments_dir=tmp_path))
