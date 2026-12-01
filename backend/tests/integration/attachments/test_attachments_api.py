"""HU26 y HU27 sobre la API real (PostgreSQL + disco temporal)."""

import uuid

import pytest

from app.modules.vision.domain.errors import VisionUnavailableError
from tests.integration.attachments.conftest import (
    MAX_BYTES,
    PER_TRANSACTION,
    THUMB_MAX_BYTES,
    AnalyzerFactory,
    AttachmentsApi,
)
from tests.unit.attachments.fakes import PNG, THUMB, WEBP
from tests.unit.vision.fakes import JPEG, FakeAnalyzer

INDEXED = "exito total 45 900 food pizza a plate of food"


@pytest.fixture
def analyzer_factory() -> AnalyzerFactory:
    return lambda: FakeAnalyzer()


async def test_subir_una_foto_la_guarda_en_disco_y_en_la_base(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att_id = uuid.uuid4()
    res = await api.upload(tx, JPEG, attachment_id=att_id)
    assert res.status_code == 201
    body = res.json()
    assert set(body) == {
        "id",
        "transaction_id",
        "content_type",
        "size_bytes",
        "indexed",
        "has_thumbnail",
        "created_at",
    }
    assert (body["id"], body["transaction_id"]) == (str(att_id), str(tx))
    assert (body["content_type"], body["size_bytes"]) == ("image/jpeg", len(JPEG))
    assert (body["indexed"], body["has_thumbnail"]) == (True, False)
    assert api.files() == [f"{api.user}/{att_id}.img"]
    assert (api.root / f"{api.user}/{att_id}.img").read_bytes() == JPEG
    row = await api.row(att_id)
    assert row is not None
    assert (row["user_id"], row["transaction_id"], row["deleted_at"]) == (api.user, tx, None)
    assert (row["search_text"], row["indexed"]) == (INDEXED, True)
    assert row["storage_key"] == f"{api.user}/{att_id}.img" and row["thumb_key"] is None


@pytest.mark.parametrize(("data", "content_type"), [(PNG, "image/png"), (WEBP, "image/webp")])
async def test_acepta_png_y_webp(api: AttachmentsApi, data: bytes, content_type: str) -> None:
    tx = await api.seed_transaction()
    res = await api.upload(tx, data, content_type)
    assert res.status_code == 201 and res.json()["content_type"] == content_type
    download = await api.get(f"/attachments/{res.json()['id']}")
    assert download.content == data and download.headers["content-type"] == content_type


async def test_reintentar_con_el_mismo_id_responde_200_y_no_duplica(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att_id = uuid.uuid4()
    first = await api.upload(tx, JPEG, attachment_id=att_id)
    again = await api.upload(tx, JPEG, attachment_id=att_id)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert len((await api.get(f"/transactions/{tx}/attachments")).json()) == 1
    assert len(api.files()) == 1
    assert api.limiter.counters == {f"vision:analyze:{api.user}": 1}  # no gasta otra cuota


async def test_el_id_de_una_foto_ajena_o_borrada_no_se_reutiliza(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att_id = uuid.uuid4()
    await api.upload(tx, JPEG, attachment_id=att_id)
    mallory = await api.seed_user()
    mallory_tx = await api.seed_transaction(mallory)
    res = await api.upload(mallory_tx, JPEG, attachment_id=att_id, user=mallory)
    assert (res.status_code, res.json()["code"]) == (422, "ATTACHMENT_ID_IN_USE")
    await api.delete(att_id)
    res = await api.upload(tx, JPEG, attachment_id=att_id)
    assert (res.status_code, res.json()["code"]) == (422, "ATTACHMENT_ID_IN_USE")


async def test_sin_cabecera_x_attachment_id_o_con_id_invalido_es_422(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    for extra in ({}, {"X-Attachment-Id": "no-es-uuid"}):
        res = await api.client.post(
            f"/transactions/{tx}/attachments",
            content=JPEG,
            headers=api.headers(**{"Content-Type": "image/jpeg", **extra}),
        )
        assert res.status_code == 422
    assert api.files() == []


async def test_listar_descargar_y_miniatura(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    first = (await api.upload(tx, JPEG)).json()
    second = (await api.upload(tx, PNG, "image/png")).json()
    listing = await api.get(f"/transactions/{tx}/attachments")
    assert listing.status_code == 200
    assert [a["id"] for a in listing.json()] == [first["id"], second["id"]]
    assert listing.headers["cache-control"] == "private, no-store"

    no_thumb = await api.get(f"/attachments/{first['id']}/thumbnail")
    assert (no_thumb.status_code, no_thumb.json()["code"]) == (404, "ATTACHMENT_NOT_FOUND")

    put = await api.thumbnail(first["id"], THUMB)
    assert put.status_code == 200
    assert put.json() == {**first, "has_thumbnail": True}
    assert api.files().count(f"{api.user}/{first['id']}.thumb") == 1
    listing = await api.get(f"/transactions/{tx}/attachments")
    assert [a["has_thumbnail"] for a in listing.json()] == [True, False]

    photo = await api.get(f"/attachments/{first['id']}")
    assert (photo.status_code, photo.content) == (200, JPEG)
    assert photo.headers["content-type"] == "image/jpeg"
    assert photo.headers["cache-control"] == "private, no-store"
    assert photo.headers["x-content-type-options"] == "nosniff"
    thumb = await api.get(f"/attachments/{first['id']}/thumbnail")
    assert (thumb.status_code, thumb.content) == (200, THUMB)
    assert thumb.headers["content-type"] == "image/jpeg"
    assert thumb.headers["cache-control"] == "private, no-store"


async def test_la_miniatura_se_puede_reemplazar(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()
    await api.thumbnail(att["id"], THUMB)
    await api.thumbnail(att["id"], THUMB + b"nueva")
    assert (await api.get(f"/attachments/{att['id']}/thumbnail")).content == THUMB + b"nueva"


async def test_miniatura_invalida(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()
    big = await api.thumbnail(att["id"], THUMB + b"\x00" * THUMB_MAX_BYTES)
    assert (big.status_code, big.json()["code"]) == (413, "THUMBNAIL_TOO_LARGE")
    png = await api.thumbnail(att["id"], PNG)
    assert (png.status_code, png.json()["code"]) == (415, "UNSUPPORTED_ATTACHMENT")
    empty = await api.thumbnail(att["id"], b"")
    assert (empty.status_code, empty.json()["code"]) == (415, "EMPTY_ATTACHMENT")
    assert [f for f in api.files() if f.endswith(".thumb")] == []


async def test_eliminar_borra_archivos_y_deja_la_fila_marcada(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()
    keep = (await api.upload(tx, PNG, "image/png")).json()
    await api.thumbnail(att["id"], THUMB)
    assert len(api.files()) == 3
    res = await api.delete(att["id"])
    assert (res.status_code, res.content) == (204, b"")
    assert api.files() == [f"{api.user}/{keep['id']}.img"]  # foto y miniatura desaparecieron
    row = await api.row(att["id"])
    assert row is not None and row["deleted_at"] is not None  # borrado lógico
    for path in ("", "/thumbnail"):
        res = await api.get(f"/attachments/{att['id']}{path}")
        assert (res.status_code, res.json()["code"]) == (404, "ATTACHMENT_NOT_FOUND")
    listing = await api.get(f"/transactions/{tx}/attachments")
    assert [a["id"] for a in listing.json()] == [keep["id"]]
    assert (await api.delete(att["id"])).status_code == 204  # repetir no falla


async def test_borrar_el_movimiento_por_sync_borra_sus_fotos_y_archivos(
    api: AttachmentsApi,
) -> None:
    tx, other_tx = await api.seed_transaction(), await api.seed_transaction()
    a = (await api.upload(tx, JPEG)).json()
    b = (await api.upload(tx, PNG, "image/png")).json()
    keep = (await api.upload(other_tx, JPEG)).json()
    await api.thumbnail(a["id"], THUMB)
    await api.delete_transaction(tx)
    assert api.files() == [f"{api.user}/{keep['id']}.img"]
    for gone in (a, b):
        row = await api.row(gone["id"])
        assert row is not None and row["deleted_at"] is not None
        assert (await api.get(f"/attachments/{gone['id']}")).status_code == 404
    assert (await api.row(keep["id"]))["deleted_at"] is None  # type: ignore[index]
    assert (await api.get(f"/transactions/{tx}/attachments")).status_code == 404
    assert [h["attachment_id"] for h in (await api.search("pizza")).json()] == [keep["id"]]
    await api.delete_transaction(tx)  # repetirlo es inofensivo


async def test_subir_a_un_movimiento_eliminado_es_404(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    await api.delete_transaction(tx)
    res = await api.upload(tx, JPEG)
    assert (res.status_code, res.json()["code"]) == (404, "TRANSACTION_NOT_FOUND")
    assert api.files() == []


async def test_tope_de_fotos_por_movimiento(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    for _ in range(PER_TRANSACTION):
        assert (await api.upload(tx, JPEG)).status_code == 201
    res = await api.upload(tx, JPEG)
    assert res.status_code == 422
    assert res.json() == {
        "code": "ATTACHMENT_LIMIT_REACHED",
        "message": "El movimiento ya tiene el máximo de fotos permitido",
    }
    assert len(api.files()) == PER_TRANSACTION
    assert (await api.upload(await api.seed_transaction(), JPEG)).status_code == 201


async def test_tamano_tipo_y_vacio(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    big = await api.upload(tx, JPEG + b"\x00" * MAX_BYTES)
    assert (big.status_code, big.json()) == (
        413,
        {"code": "ATTACHMENT_TOO_LARGE", "message": "La foto es demasiado grande"},
    )
    assert (await api.upload(tx, JPEG + b"\x00" * (MAX_BYTES - len(JPEG)))).status_code == 201
    for data, ct, code in [
        (b"%PDF-1.7 no soy imagen", "image/jpeg", "UNSUPPORTED_ATTACHMENT"),
        (PNG, "image/jpeg", "UNSUPPORTED_ATTACHMENT"),
        (JPEG, "application/pdf", "UNSUPPORTED_ATTACHMENT"),
        (b"", "image/jpeg", "EMPTY_ATTACHMENT"),
    ]:
        res = await api.upload(tx, data, ct)
        assert (res.status_code, res.json()["code"]) == (415, code)
    assert len(api.files()) == 1


async def test_cuerpo_en_trozos_sin_content_length_tambien_se_limita(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()

    async def chunks():  # type: ignore[no-untyped-def]
        for _ in range(5):
            yield JPEG + b"\x00" * (MAX_BYTES // 2)

    res = await api.client.post(
        f"/transactions/{tx}/attachments",
        content=chunks(),
        headers=api.headers(**{"Content-Type": "image/jpeg", "X-Attachment-Id": str(uuid.uuid4())}),
    )
    assert res.status_code == 413 and api.files() == []
    big_thumb = await api.client.put(
        f"/attachments/{(await api.upload(tx, JPEG)).json()['id']}/thumbnail",
        content=chunks(),
        headers=api.headers(**{"Content-Type": "image/jpeg"}),
    )
    assert big_thumb.status_code == 413


async def test_sin_sesion_responde_401(api: AttachmentsApi) -> None:
    tx, att = uuid.uuid4(), uuid.uuid4()
    calls = [
        api.client.post(f"/transactions/{tx}/attachments", content=JPEG),
        api.client.get(f"/transactions/{tx}/attachments"),
        api.client.get(f"/attachments/{att}"),
        api.client.get(f"/attachments/{att}/thumbnail"),
        api.client.put(f"/attachments/{att}/thumbnail", content=THUMB),
        api.client.delete(f"/attachments/{att}"),
        api.client.get("/attachments/search", params={"q": "pizza"}),
    ]
    for call in calls:
        assert (await call).status_code == 401


# --- fallos de Azure: la foto se guarda igual ------------------------------------------------


class _Down:
    async def analyze(self, image: bytes, content_type: str):  # type: ignore[no-untyped-def]
        raise VisionUnavailableError


@pytest.mark.parametrize("analyzer_factory", [lambda: _Down()])
async def test_azure_caido_guarda_la_foto_sin_indexar(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    res = await api.upload(tx, JPEG)
    assert res.status_code == 201 and res.json()["indexed"] is False
    assert len(api.files()) == 1
    row = await api.row(res.json()["id"])
    assert row is not None and (row["indexed"], row["search_text"]) == (False, "")
    assert (await api.get(f"/attachments/{res.json()['id']}")).content == JPEG
    assert (await api.search("pizza")).json() == []


async def test_sin_clave_de_azure_la_foto_se_guarda_sin_indexar(
    api: AttachmentsApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.attachments.api import deps

    api.app.dependency_overrides.pop(deps.get_attachment_analyzer)  # el real: sin clave
    tx = await api.seed_transaction()
    res = await api.upload(tx, JPEG)
    assert res.status_code == 201 and res.json()["indexed"] is False


async def test_cuota_agotada_guarda_la_foto_sin_indexar(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    results = [(await api.upload(tx, JPEG)).json()["indexed"] for _ in range(PER_TRANSACTION)]
    assert results == [True] * PER_TRANSACTION
    tx2 = await api.seed_transaction()
    assert (await api.upload(tx2, JPEG)).json()["indexed"] is True  # 4.ª: último de la cuota
    assert (await api.upload(tx2, JPEG)).json()["indexed"] is False  # 5.ª: sin cuota, igual 201
    assert len(api.files()) == 5


# --- buscador ----------------------------------------------------------------------------


async def test_buscar_por_texto_etiqueta_y_palabra_en_espanol(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()
    expected = [{"attachment_id": att["id"], "transaction_id": str(tx)}]
    for q in ["restaurante", "TOTAL 45", "Éxito", "pizza", "comida"]:
        res = await api.search(q)
        assert (res.status_code, res.json()) == (200, expected), q
        assert res.headers["cache-control"] == "private, no-store"
    assert (await api.search("farmacia")).json() == []
    assert (await api.search("restaurante 999")).json() == []


async def test_buscar_ordena_por_fecha_desc_y_corta_en_50(api: AttachmentsApi) -> None:
    ids = []
    for _ in range(PER_TRANSACTION):
        ids.append((await api.upload(await api.seed_transaction(), JPEG)).json()["id"])
    hits = (await api.search("pizza")).json()
    assert [h["attachment_id"] for h in hits] == list(reversed(ids))
    async with api.maker() as s:
        from sqlalchemy import text

        await s.execute(
            text(
                "INSERT INTO attachments (id, user_id, transaction_id, content_type, size_bytes, "
                "storage_key, search_text, indexed, created_at) "
                "SELECT gen_random_uuid(), user_id, transaction_id, content_type, 1, 'k', "
                "'pizza', true, created_at - make_interval(secs => g) "
                "FROM attachments, generate_series(1, 60) g WHERE id = :i"
            ),
            {"i": ids[0]},
        )
        await s.commit()
    assert len((await api.search("pizza")).json()) == 50


@pytest.mark.parametrize("q", ["!!!", "   ", "a", "%", "日本"])
async def test_busqueda_sin_palabras_utiles_es_422(api: AttachmentsApi, q: str) -> None:
    res = await api.search(q)
    assert res.status_code == 422 and res.json()["code"] == "INVALID_SEARCH_QUERY"


async def test_busqueda_con_limites_y_sin_parametros_extra(api: AttachmentsApi) -> None:
    assert (await api.search("")).status_code == 422
    assert (await api.search("x" * 101)).status_code == 422
    assert (await api.search("x" * 100)).status_code == 200
    res = await api.client.get(
        "/attachments/search",
        params={"q": "pizza", "user_id": str(uuid.uuid4())},
        headers=api.headers(),
    )
    assert res.status_code == 422
    assert (await api.client.get("/attachments/search", headers=api.headers())).status_code == 422


async def test_los_comodines_de_like_no_funcionan_en_el_repositorio(api: AttachmentsApi) -> None:
    from app.modules.attachments.domain.search import SearchQuery
    from app.modules.attachments.infrastructure.repository import SqlAttachmentRepository

    await api.upload(await api.seed_transaction(), JPEG)  # su texto contiene "pizza"
    async with api.maker() as s:
        repo = SqlAttachmentRepository(s)
        for variant in ["pi_za", "pi%", "%", "_", "p%a"]:
            assert await repo.search(api.user, SearchQuery(((variant,),)), 50) == [], variant
        found = await repo.search(api.user, SearchQuery((("zzz", "pizza"),)), 50)
        assert len(found) == 1


# --- contrato ----------------------------------------------------------------------------


async def test_cors_permite_put_delete_y_la_cabecera_del_id(api: AttachmentsApi) -> None:
    for method in ("PUT", "DELETE", "POST"):
        res = await api.client.options(
            "/attachments/x",
            headers={
                "Origin": "http://localhost:4200",
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "authorization,content-type,x-attachment-id",
            },
        )
        assert res.status_code == 200, method
        assert method in res.headers["access-control-allow-methods"]
        assert "x-attachment-id" in res.headers["access-control-allow-headers"].lower()
    other = await api.client.options(
        "/attachments/x",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "DELETE"},
    )
    assert other.status_code == 400


async def test_openapi_documenta_los_endpoints(api: AttachmentsApi) -> None:
    spec = (await api.client.get("/openapi.json")).json()
    paths = spec["paths"]
    assert set(paths["/transactions/{transaction_id}/attachments"]) == {"post", "get"}
    assert set(paths["/attachments/{attachment_id}"]) == {"get", "delete"}
    assert set(paths["/attachments/{attachment_id}/thumbnail"]) == {"get", "put"}
    assert set(paths["/attachments/search"]) == {"get"}
    post = paths["/transactions/{transaction_id}/attachments"]["post"]
    assert set(post["requestBody"]["content"]) == {"image/jpeg", "image/png", "image/webp"}
    assert {"200", "201", "404", "413", "415", "422"} <= set(post["responses"])
    assert set(
        paths["/attachments/{attachment_id}/thumbnail"]["put"]["requestBody"]["content"]
    ) == {"image/jpeg"}
