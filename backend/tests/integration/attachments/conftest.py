"""Cliente HTTP para los comprobantes (HU26/HU27) con PostgreSQL real y disco temporal.

Se usan las migraciones reales (FK, índices, borrado). El JWT se sustituye por `FakeAccess`
("access:<uuid>"), Redis por `FakeLimiter` y Azure por un analizador falso, y los archivos van
a una carpeta de `tmp_path`: la prueba nunca escribe en la carpeta real del servidor.
"""

import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.main import create_app
from app.modules.attachments.api import deps as attachments_deps
from app.modules.auth.api import deps as auth_deps
from app.modules.vision.application.ports import ImageAnalyzer
from app.shared.db import get_session
from tests.conftest import TEST_URL
from tests.unit.auth.fakes import FakeAccess, FakeLimiter
from tests.unit.vision.fakes import FakeAnalyzer

MAX_BYTES = 2000
THUMB_MAX_BYTES = 300
PER_TRANSACTION = 3
INDEX_PER_HOUR = 4

AnalyzerFactory = Callable[[], ImageAnalyzer]


class AttachmentsApi:
    def __init__(
        self,
        app: FastAPI,
        client: httpx.AsyncClient,
        limiter: FakeLimiter,
        root: Path,
        maker: async_sessionmaker[AsyncSession],
    ) -> None:
        self.app = app
        self.client = client
        self.limiter = limiter
        self.root = root  # carpeta del almacén en disco
        self.maker = maker
        self.user = uuid.uuid4()

    # --- datos ---------------------------------------------------------------------------

    async def seed_user(self, user: uuid.UUID | None = None) -> uuid.UUID:
        user = user or uuid.uuid4()
        async with self.maker() as s:
            await s.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:i, :e, 'x')"),
                {"i": user, "e": f"{user}@correo.com"},
            )
            await s.commit()
        return user

    async def seed_transaction(self, user: uuid.UUID | None = None) -> uuid.UUID:
        """Crea categoría y gasto por la sincronización real, como lo haría la app."""
        user = user or self.user
        category, tx = uuid.uuid4(), uuid.uuid4()
        now = "2026-12-01T10:00:00Z"
        res = await self.push(
            user,
            {
                "entity": "category",
                "op": "upsert",
                "id": str(category),
                "data": {
                    "name": f"Comida {category.hex[:8]}",
                    "type": "expense",
                    "icon": "restaurant",
                    "color": "#F97316",
                    "created_at": now,
                },
            },
            {
                "entity": "transaction",
                "op": "upsert",
                "id": str(tx),
                "data": {
                    "type": "expense",
                    "amount_minor": 4_590_000,
                    "category_id": str(category),
                    "occurred_on": "2026-12-01",
                    "created_at": now,
                },
            },
        )
        assert res.json()["rejected"] == [], res.text
        return tx

    async def push(self, user: uuid.UUID, *changes: dict[str, Any]) -> httpx.Response:
        return await self.client.post(
            "/sync/push", json={"changes": list(changes)}, headers=self.headers(user)
        )

    async def delete_transaction(self, tx: uuid.UUID, user: uuid.UUID | None = None) -> None:
        res = await self.push(
            user or self.user, {"entity": "transaction", "op": "delete", "id": str(tx), "data": {}}
        )
        assert res.json()["applied"] == [str(tx)], res.text

    async def row(self, attachment_id: uuid.UUID | str) -> dict[str, Any] | None:
        async with self.maker() as s:
            res = await s.execute(
                text("SELECT * FROM attachments WHERE id = :i"), {"i": str(attachment_id)}
            )
            row = res.mappings().first()
            return dict(row) if row else None

    def files(self) -> list[str]:
        """Rutas (relativas a la carpeta del almacén) de todos los archivos guardados."""
        if not self.root.exists():
            return []
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())

    def use_analyzer(self, factory: AnalyzerFactory) -> None:
        self.app.dependency_overrides[attachments_deps.get_attachment_analyzer] = factory

    # --- peticiones ----------------------------------------------------------------------

    def headers(self, user: uuid.UUID | None = None, **extra: str) -> dict[str, str]:
        return {"Authorization": f"Bearer access:{user or self.user}", **extra}

    async def upload(
        self,
        tx: uuid.UUID,
        data: bytes,
        content_type: str = "image/jpeg",
        attachment_id: uuid.UUID | None = None,
        user: uuid.UUID | None = None,
    ) -> httpx.Response:
        return await self.client.post(
            f"/transactions/{tx}/attachments",
            content=data,
            headers=self.headers(
                user,
                **{
                    "Content-Type": content_type,
                    "X-Attachment-Id": str(attachment_id or uuid.uuid4()),
                },
            ),
        )

    async def thumbnail(
        self, attachment_id: uuid.UUID | str, data: bytes, user: uuid.UUID | None = None
    ) -> httpx.Response:
        return await self.client.put(
            f"/attachments/{attachment_id}/thumbnail",
            content=data,
            headers=self.headers(user, **{"Content-Type": "image/jpeg"}),
        )

    async def get(self, path: str, user: uuid.UUID | None = None) -> httpx.Response:
        return await self.client.get(path, headers=self.headers(user))

    async def delete(self, attachment_id: uuid.UUID | str, user: uuid.UUID | None = None):  # type: ignore[no-untyped-def]
        return await self.client.delete(f"/attachments/{attachment_id}", headers=self.headers(user))

    async def search(self, q: str, user: uuid.UUID | None = None) -> httpx.Response:
        return await self.client.get(
            "/attachments/search", params={"q": q}, headers=self.headers(user)
        )


@pytest.fixture
def analyzer_factory() -> AnalyzerFactory:
    return lambda: FakeAnalyzer()


@pytest_asyncio.fixture
async def api(
    migrated_database: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    analyzer_factory: AnalyzerFactory,
) -> AsyncIterator[AttachmentsApi]:
    root = tmp_path / "almacen"
    monkeypatch.setenv("JWT_SECRET", "attachments-test-secret-" + "x" * 32)
    monkeypatch.setenv("ATTACHMENTS_DIR", str(root))
    monkeypatch.setenv("ATTACHMENT_MAX_BYTES", str(MAX_BYTES))
    monkeypatch.setenv("ATTACHMENT_THUMBNAIL_MAX_BYTES", str(THUMB_MAX_BYTES))
    monkeypatch.setenv("ATTACHMENT_MAX_PER_TRANSACTION", str(PER_TRANSACTION))
    monkeypatch.setenv("VISION_REQUESTS_PER_HOUR", str(INDEX_PER_HOUR))
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:4200")
    get_settings.cache_clear()
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as c:
        await c.execute(text("TRUNCATE users CASCADE"))

    async def session() -> AsyncIterator[AsyncSession]:
        async with maker() as s:
            yield s

    limiter = FakeLimiter()
    app = create_app()
    app.dependency_overrides.update(
        {
            get_session: session,
            auth_deps.get_access_tokens: lambda: FakeAccess(),
            attachments_deps.get_attachment_counter: lambda: limiter,
            attachments_deps.get_attachment_analyzer: analyzer_factory,
        }
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        attachments = AttachmentsApi(app, client, limiter, root, maker)
        await attachments.seed_user(attachments.user)
        yield attachments
    async with engine.begin() as c:
        await c.execute(text("TRUNCATE users CASCADE"))
    await engine.dispose()
    get_settings.cache_clear()
