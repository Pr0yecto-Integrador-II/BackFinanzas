"""HU26 e indexado de HU27: casos de uso con dobles en memoria."""

import logging
import uuid

import pytest

from app.modules.attachments.domain.errors import (
    AttachmentIdInUseError,
    AttachmentTooLargeError,
    EmptyAttachmentError,
    TooManyAttachmentsError,
    TransactionNotFoundError,
    UnsupportedAttachmentError,
)
from tests.unit.attachments.fakes import JPEG, PNG, WEBP, FailingUoW, FakeAnalyzer, World


async def test_guarda_la_foto_y_la_indexa() -> None:
    w = World()
    att_id = uuid.uuid4()
    result = await w.upload.execute(w.user, w.tx, att_id, JPEG, "image/jpeg")
    a = result.attachment
    assert result.created is True
    assert (a.id, a.user_id, a.transaction_id) == (att_id, w.user, w.tx)
    assert (a.content_type, a.size_bytes, a.indexed, a.thumb_key) == (
        "image/jpeg",
        len(JPEG),
        True,
        None,
    )
    assert a.created_at == w.clock.now()
    assert a.search_text == "exito total 45 900 food pizza a plate of food"
    assert a.storage_key == f"{w.user}/{att_id}.img"
    assert w.storage.files == {a.storage_key: JPEG}
    assert w.repo.items[att_id] == a
    assert w.uow.commits == 1
    assert w.analyzer.calls == [(len(JPEG), "image/jpeg")]
    assert w.limiter.counters == {f"vision:analyze:{w.user}": 1}


@pytest.mark.parametrize(
    ("data", "declared"),
    [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp"), (JPEG, "IMAGE/JPEG; q=1")],
)
async def test_acepta_jpeg_png_y_webp(data: bytes, declared: str) -> None:
    w = World()
    result = await w.upload.execute(w.user, w.tx, uuid.uuid4(), data, declared)
    assert result.attachment.content_type == declared.split(";")[0].lower()
    assert w.analyzer.calls[0][1] == result.attachment.content_type  # webp también se analiza


async def test_reintentar_el_mismo_id_no_duplica_ni_gasta_cuota() -> None:
    w = World()
    att_id = uuid.uuid4()
    first = await w.upload.execute(w.user, w.tx, att_id, JPEG, "image/jpeg")
    again = await w.upload.execute(w.user, w.tx, att_id, JPEG, "image/jpeg")
    assert (again.created, again.attachment) == (False, first.attachment)
    assert len(w.repo.items) == 1 and len(w.storage.files) == 1
    assert len(w.analyzer.calls) == 1 and w.uow.commits == 1


async def test_id_ajeno_o_de_otro_movimiento_o_borrado_es_422() -> None:
    w = World()
    att_id = await w.add()
    other_tx = w.transactions.add(w.user)
    with pytest.raises(AttachmentIdInUseError) as exc:
        await w.upload.execute(w.user, other_tx, att_id, JPEG, "image/jpeg")
    assert exc.value.code == "ATTACHMENT_ID_IN_USE"
    stranger_tx = w.transactions.add(w.other)
    with pytest.raises(AttachmentIdInUseError):
        await w.upload.execute(w.other, stranger_tx, att_id, JPEG, "image/jpeg")
    await w.delete.execute(w.user, att_id)
    with pytest.raises(AttachmentIdInUseError):
        await w.upload.execute(w.user, w.tx, att_id, JPEG, "image/jpeg")


async def test_movimiento_ajeno_inexistente_o_eliminado_es_404() -> None:
    w = World()
    stranger_tx = w.transactions.add(w.other)
    for tx in (stranger_tx, uuid.uuid4()):
        with pytest.raises(TransactionNotFoundError) as exc:
            await w.upload.execute(w.user, tx, uuid.uuid4(), JPEG, "image/jpeg")
        assert exc.value.code == "TRANSACTION_NOT_FOUND"
    assert w.storage.files == {} and w.analyzer.calls == []


async def test_rechaza_vacia_grande_y_falsa_sin_guardar_ni_gastar_cuota() -> None:
    w = World()
    cases: list[tuple[bytes, str, type[Exception]]] = [
        (b"", "image/jpeg", EmptyAttachmentError),
        (JPEG + b"\x00" * w.MAX, "image/jpeg", AttachmentTooLargeError),
        (b"%PDF-1.7 no soy imagen", "image/jpeg", UnsupportedAttachmentError),
        (PNG, "image/jpeg", UnsupportedAttachmentError),
        (JPEG, "image/gif", UnsupportedAttachmentError),
    ]
    for data, declared, error in cases:
        with pytest.raises(error):
            await w.upload.execute(w.user, w.tx, uuid.uuid4(), data, declared)
    assert w.storage.files == {} and w.repo.items == {}
    assert w.analyzer.calls == [] and w.limiter.counters == {} and w.uow.commits == 0


async def test_tope_de_fotos_por_movimiento() -> None:
    w = World()
    for _ in range(w.PER_TX):
        await w.add()
    with pytest.raises(TooManyAttachmentsError) as exc:
        await w.upload.execute(w.user, w.tx, uuid.uuid4(), JPEG, "image/jpeg")
    assert exc.value.code == "ATTACHMENT_LIMIT_REACHED"
    assert len(w.storage.files) == w.PER_TX
    other_tx = w.transactions.add(w.user)
    await w.add(tx=other_tx)  # el tope es por movimiento
    first = next(iter(w.repo.items))
    await w.delete.execute(w.user, first)
    await w.add()  # al borrar una se libera un lugar


@pytest.mark.parametrize("failure", ["down", "no_quota"])
async def test_si_indexar_falla_la_foto_se_guarda_sin_indexar(failure: str) -> None:
    w = World(analyzer=FakeAnalyzer(down=failure == "down"))
    if failure == "no_quota":
        w.limiter.counters[f"vision:analyze:{w.user}"] = w.INDEX_LIMIT
    result = await w.upload.execute(w.user, w.tx, uuid.uuid4(), JPEG, "image/jpeg")
    assert result.created is True
    assert (result.attachment.indexed, result.attachment.search_text) == (False, "")
    assert w.storage.files == {result.attachment.storage_key: JPEG}
    assert w.uow.commits == 1
    assert len(w.analyzer.calls) == (1 if failure == "down" else 0)
    assert w.limiter.counters[f"vision:analyze:{w.user}"] == (
        1 if failure == "down" else w.INDEX_LIMIT + 1
    )


async def test_si_el_contador_falla_la_foto_se_guarda_igual() -> None:
    class BrokenCounter:
        async def incr(self, key: str, window_seconds: int) -> int:
            raise ConnectionError("redis caído")

    w = World()
    w.upload._counter = BrokenCounter()  # noqa: SLF001
    result = await w.upload.execute(w.user, w.tx, uuid.uuid4(), JPEG, "image/jpeg")
    assert result.attachment.indexed is False and w.analyzer.calls == []


async def test_el_aviso_de_fallo_no_incluye_texto_ni_imagen(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Leaky:
        async def analyze(self, image: bytes, content_type: str) -> object:
            raise ValueError("CUENTA 123-456 " + image.decode("latin-1"))

    w = World()
    w.upload._analyzer = Leaky()  # type: ignore[assignment]  # noqa: SLF001
    with caplog.at_level(logging.DEBUG):
        await w.upload.execute(w.user, w.tx, uuid.uuid4(), JPEG, "image/jpeg")
    assert "ValueError" in caplog.text
    assert "123-456" not in caplog.text and "\xff" not in caplog.text


async def test_si_la_base_falla_no_queda_el_archivo() -> None:
    w = World(uow=FailingUoW())
    with pytest.raises(RuntimeError):
        await w.upload.execute(w.user, w.tx, uuid.uuid4(), JPEG, "image/jpeg")
    assert w.storage.files == {}
