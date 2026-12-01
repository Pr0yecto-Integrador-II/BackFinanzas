"""HU26/HU27: miniatura, descarga, listado, borrado y búsqueda."""

import uuid

import pytest

from app.modules.attachments.domain.entities import Attachment
from app.modules.attachments.domain.errors import (
    AttachmentFileMissingError,
    AttachmentNotFoundError,
    EmptyAttachmentError,
    InvalidSearchQueryError,
    ThumbnailTooLargeError,
    TransactionNotFoundError,
    UnsupportedAttachmentError,
)
from app.modules.attachments.domain.search import SEARCH_LIMIT
from tests.unit.attachments.fakes import PNG, THUMB, WEBP, World

# --- miniatura ---------------------------------------------------------------------------


async def test_sube_y_reemplaza_la_miniatura() -> None:
    w = World()
    att_id = await w.add()
    a = await w.thumbnail.execute(w.user, att_id, THUMB)
    assert (a.has_thumbnail, a.thumb_key) == (True, f"{w.user}/{att_id}.thumb")
    assert w.repo.items[att_id].thumb_key == a.thumb_key
    assert w.storage.files[a.thumb_key] == THUMB
    again = await w.thumbnail.execute(w.user, att_id, THUMB + b"2")
    assert again.thumb_key == a.thumb_key and w.storage.files[a.thumb_key] == THUMB + b"2"


async def test_miniatura_invalida() -> None:
    w = World()
    att_id = await w.add()
    for data, error in [
        (b"", EmptyAttachmentError),
        (THUMB + b"\x00" * 100, ThumbnailTooLargeError),
        (PNG, UnsupportedAttachmentError),
        (b"basura", UnsupportedAttachmentError),
    ]:
        with pytest.raises(error):
            await w.thumbnail.execute(w.user, att_id, data)
    assert w.repo.items[att_id].thumb_key is None


async def test_miniatura_de_foto_ajena_inexistente_o_borrada_es_404() -> None:
    w = World()
    att_id = await w.add()
    with pytest.raises(AttachmentNotFoundError):
        await w.thumbnail.execute(w.other, att_id, THUMB)
    with pytest.raises(AttachmentNotFoundError):
        await w.thumbnail.execute(w.user, uuid.uuid4(), THUMB)
    await w.delete.execute(w.user, att_id)
    with pytest.raises(AttachmentNotFoundError):
        await w.thumbnail.execute(w.user, att_id, THUMB)
    assert w.storage.files == {}


# --- descarga ----------------------------------------------------------------------------


async def test_descarga_los_bytes_con_su_tipo() -> None:
    w = World()
    att_id = await w.add(WEBP, "image/webp")
    content = await w.download.execute(w.user, att_id)
    assert (content.data, content.content_type) == (WEBP, "image/webp")


async def test_descarga_la_miniatura_siempre_jpeg() -> None:
    w = World()
    att_id = await w.add(PNG, "image/png")
    with pytest.raises(AttachmentNotFoundError):  # aún sin miniatura
        await w.download_thumbnail.execute(w.user, att_id)
    await w.thumbnail.execute(w.user, att_id, THUMB)
    content = await w.download_thumbnail.execute(w.user, att_id)
    assert (content.data, content.content_type) == (THUMB, "image/jpeg")


async def test_descarga_ajena_borrada_o_sin_archivo_es_404() -> None:
    w = World()
    att_id = await w.add()
    await w.thumbnail.execute(w.user, att_id, THUMB)
    for use_case in (w.download, w.download_thumbnail):
        with pytest.raises(AttachmentNotFoundError):
            await use_case.execute(w.other, att_id)
        with pytest.raises(AttachmentNotFoundError):
            await use_case.execute(w.user, uuid.uuid4())
    w.storage.files.clear()  # la fila existe pero el archivo se perdió
    for use_case in (w.download, w.download_thumbnail):
        with pytest.raises(AttachmentFileMissingError):
            await use_case.execute(w.user, att_id)
    await w.delete.execute(w.user, att_id)
    for use_case in (w.download, w.download_thumbnail):
        with pytest.raises(AttachmentNotFoundError):
            await use_case.execute(w.user, att_id)


# --- listado -----------------------------------------------------------------------------


async def test_lista_las_fotos_vigentes_del_movimiento_en_orden() -> None:
    w = World()
    first, second, dropped = await w.add(), await w.add(), await w.add()
    other_tx = w.transactions.add(w.user)
    await w.add(tx=other_tx)
    await w.delete.execute(w.user, dropped)
    assert [a.id for a in await w.list.execute(w.user, w.tx)] == [first, second]


async def test_lista_de_movimiento_ajeno_o_inexistente_es_404() -> None:
    w = World()
    await w.add()
    for tx in (w.tx, uuid.uuid4()):
        with pytest.raises(TransactionNotFoundError):
            await w.list.execute(w.other, tx)


# --- borrado -----------------------------------------------------------------------------


async def test_borrar_elimina_archivo_y_miniatura_y_marca_la_fila() -> None:
    w = World()
    att_id = await w.add()
    keep = await w.add()
    await w.thumbnail.execute(w.user, att_id, THUMB)
    commits = w.uow.commits
    await w.delete.execute(w.user, att_id)
    assert set(w.storage.files) == {w.repo.items[keep].storage_key}  # solo queda la otra
    assert w.repo.items[att_id].deleted_at == w.clock.now()  # la fila sigue, marcada
    assert w.uow.commits == commits + 1


async def test_borrar_es_idempotente_para_el_dueno_y_404_para_otros() -> None:
    w = World()
    att_id = await w.add()
    await w.delete.execute(w.user, att_id)
    first = w.repo.items[att_id].deleted_at
    w.clock.advance(hours=1)
    commits = w.uow.commits
    await w.delete.execute(w.user, att_id)
    assert w.repo.items[att_id].deleted_at == first and w.uow.commits == commits
    with pytest.raises(AttachmentNotFoundError):
        await w.delete.execute(w.other, att_id)
    with pytest.raises(AttachmentNotFoundError):
        await w.delete.execute(w.user, uuid.uuid4())


async def test_ajeno_no_borra_nada() -> None:
    w = World()
    att_id = await w.add()
    with pytest.raises(AttachmentNotFoundError):
        await w.delete.execute(w.other, att_id)
    assert w.repo.items[att_id].deleted_at is None and len(w.storage.files) == 1


async def test_borrar_el_movimiento_borra_sus_fotos_sin_confirmar() -> None:
    w = World()
    a, b = await w.add(), await w.add()
    await w.thumbnail.execute(w.user, a, THUMB)
    other_tx = w.transactions.add(w.user)
    keep = await w.add(tx=other_tx)
    commits = w.uow.commits
    await w.delete_of_transaction.execute(w.user, w.tx)
    assert set(w.storage.files) == {w.repo.items[keep].storage_key}
    assert w.repo.items[a].deleted_at == w.repo.items[b].deleted_at == w.clock.now()
    assert w.repo.items[keep].deleted_at is None
    assert w.uow.commits == commits  # confirma quien lo llama
    await w.delete_of_transaction.execute(w.user, w.tx)  # sin fotos vigentes: no hace nada
    await w.delete_of_transaction.execute(w.other, other_tx)  # ajeno: no toca nada
    assert w.repo.items[keep].deleted_at is None


# --- búsqueda ----------------------------------------------------------------------------


async def test_busca_por_texto_etiqueta_y_diccionario_solo_del_usuario() -> None:
    w = World()
    mine = await w.add()
    await w.add(user=w.other, tx=w.transactions.add(w.other))
    # el doble indexa "exito total 45 900 food pizza a plate of food"
    for q in ["restaurante", "TOTAL 45", "pizza", "Éxito", "comida pizza"]:
        hits = await w.search.execute(w.user, q)
        assert [(h.attachment_id, h.transaction_id) for h in hits] == [(mine, w.tx)], q
    assert await w.search.execute(w.user, "farmacia") == []
    assert await w.search.execute(w.user, "restaurante total 999") == []  # Y entre palabras


async def test_la_busqueda_ordena_por_fecha_desc_y_tiene_tope() -> None:
    w = World()
    ids = [await w.add() for _ in range(3)]
    hits = await w.search.execute(w.user, "pizza")
    assert [h.attachment_id for h in hits] == list(reversed(ids))
    assert SEARCH_LIMIT == 50
    tx = w.transactions.add(w.user)
    for _ in range(SEARCH_LIMIT + 5):
        new_id = uuid.uuid4()
        w.repo.items[new_id] = Attachment(
            id=new_id,
            user_id=w.user,
            transaction_id=tx,
            content_type="image/jpeg",
            size_bytes=1,
            storage_key="k",
            created_at=w.clock.now(),
            search_text="pizza",
        )
    assert len(await w.search.execute(w.user, "pizza")) == SEARCH_LIMIT


async def test_las_fotos_borradas_y_no_indexadas_no_aparecen() -> None:
    w = World()
    gone = await w.add()
    await w.delete.execute(w.user, gone)
    w.analyzer.down = True
    await w.add()  # sin indexar
    assert await w.search.execute(w.user, "pizza") == []


async def test_busqueda_sin_palabras_utiles_es_422() -> None:
    w = World()
    with pytest.raises(InvalidSearchQueryError):
        await w.search.execute(w.user, "!!!")
