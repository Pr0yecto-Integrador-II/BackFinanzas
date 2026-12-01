import dataclasses
import uuid
from datetime import datetime

from app.modules.attachments.domain.entities import Attachment, SearchHit
from app.modules.attachments.domain.errors import AttachmentFileMissingError
from app.modules.attachments.domain.search import SearchQuery
from tests.unit.auth.fakes import FakeClock, FakeLimiter, FakeUoW
from tests.unit.vision.fakes import JPEG, PNG, FakeAnalyzer

WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 16
THUMB = b"\xff\xd8\xff\xe0" + b"\x01" * 16

__all__ = ["JPEG", "PNG", "THUMB", "WEBP", "FakeAnalyzer", "FakeLimiter"]


class FakeAttachments:
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, Attachment] = {}

    async def get(self, attachment_id: uuid.UUID) -> Attachment | None:
        return self.items.get(attachment_id)

    async def add(self, attachment: Attachment) -> None:
        self.items[attachment.id] = attachment

    def _active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> list[Attachment]:
        return sorted(
            (
                a
                for a in self.items.values()
                if a.user_id == user_id
                and a.transaction_id == transaction_id
                and a.deleted_at is None
            ),
            key=lambda a: a.created_at,
        )

    async def count_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> int:
        return len(self._active(user_id, transaction_id))

    async def list_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> list[Attachment]:
        return self._active(user_id, transaction_id)

    async def set_thumbnail(self, attachment_id: uuid.UUID, thumb_key: str) -> None:
        self.items[attachment_id] = dataclasses.replace(
            self.items[attachment_id], thumb_key=thumb_key
        )

    async def mark_deleted(self, attachment_id: uuid.UUID, at: datetime) -> None:
        self.items[attachment_id] = dataclasses.replace(self.items[attachment_id], deleted_at=at)

    async def search(self, user_id: uuid.UUID, query: SearchQuery, limit: int) -> list[SearchHit]:
        found = sorted(
            (
                a
                for a in self.items.values()
                if a.user_id == user_id and a.deleted_at is None and query.matches(a.search_text)
            ),
            key=lambda a: a.created_at,
            reverse=True,
        )
        return [SearchHit(a.id, a.transaction_id) for a in found[:limit]]


class FakeStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.fail_on_save = False

    async def save(self, key: str, data: bytes) -> None:
        self.files[key] = data

    async def read(self, key: str) -> bytes:
        if key not in self.files:
            raise AttachmentFileMissingError
        return self.files[key]

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)


class FakeTransactions:
    def __init__(self) -> None:
        self.active: set[tuple[uuid.UUID, uuid.UUID]] = set()

    def add(self, user_id: uuid.UUID) -> uuid.UUID:
        tx = uuid.uuid4()
        self.active.add((user_id, tx))
        return tx

    async def is_active(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> bool:
        return (user_id, transaction_id) in self.active


class FailingUoW(FakeUoW):
    async def commit(self) -> None:
        raise RuntimeError("la base de datos falló")


class World:
    """Casos de uso de `attachments` conectados a dobles en memoria."""

    MAX = 1000
    PER_TX = 3
    INDEX_LIMIT = 5

    def __init__(self, analyzer: FakeAnalyzer | None = None, uow: FakeUoW | None = None) -> None:
        from app.modules.attachments.application.delete import (
            DeleteAttachment,
            DeleteTransactionAttachments,
        )
        from app.modules.attachments.application.download import (
            DownloadAttachment,
            DownloadThumbnail,
        )
        from app.modules.attachments.application.queries import ListAttachments, SearchAttachments
        from app.modules.attachments.application.thumbnail import UploadThumbnail
        from app.modules.attachments.application.upload import UploadAttachment

        self.user = uuid.uuid4()
        self.other = uuid.uuid4()
        self.clock = FakeClock()
        self.repo = FakeAttachments()
        self.storage = FakeStorage()
        self.transactions = FakeTransactions()
        self.analyzer = analyzer or FakeAnalyzer()
        self.limiter = FakeLimiter()
        self.uow = uow or FakeUoW()
        self.tx = self.transactions.add(self.user)
        self.upload = UploadAttachment(
            self.repo,
            self.storage,
            self.transactions,
            self.analyzer,
            self.limiter,
            self.uow,
            self.clock,
            max_bytes=self.MAX,
            max_per_transaction=self.PER_TX,
            index_requests_per_hour=self.INDEX_LIMIT,
        )
        self.thumbnail = UploadThumbnail(self.repo, self.storage, self.uow, 100)
        self.download = DownloadAttachment(self.repo, self.storage)
        self.download_thumbnail = DownloadThumbnail(self.repo, self.storage)
        self.delete = DeleteAttachment(self.repo, self.storage, self.uow, self.clock)
        self.delete_of_transaction = DeleteTransactionAttachments(
            self.repo, self.storage, self.clock
        )
        self.list = ListAttachments(self.repo, self.transactions)
        self.search = SearchAttachments(self.repo)

    async def add(
        self,
        data: bytes = JPEG,
        content_type: str = "image/jpeg",
        tx: uuid.UUID | None = None,
        user: uuid.UUID | None = None,
    ) -> uuid.UUID:
        attachment_id = uuid.uuid4()
        await self.upload.execute(
            user or self.user, tx or self.tx, attachment_id, data, content_type
        )
        self.clock.advance(minutes=1)
        return attachment_id
