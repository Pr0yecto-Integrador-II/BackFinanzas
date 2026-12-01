"""HU26/HU27: privacidad de los comprobantes, entradas hostiles y nada sensible en logs."""

import json
import logging
import uuid
from pathlib import Path

import pytest

from app.modules.attachments.domain.entities import Attachment
from app.modules.vision.domain.entities import ImageAnalysis, Tag
from tests.integration.attachments.conftest import (
    MAX_BYTES,
    PER_TRANSACTION,
    AttachmentsApi,
    analyzer_factory,
    api,
)
from tests.unit.attachments.fakes import PNG, THUMB
from tests.unit.auth.fakes import FakeClock
from tests.unit.vision.fakes import JPEG

__all__ = ["analyzer_factory", "api"]


def _names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


BACKEND = Path(__file__).resolve().parents[2]
SECRET_TEXT = "CUENTA-123-456-TITULAR-SECRETO"
IMAGE_MARK = b"MARCA-UNICA-DE-LA-IMAGEN"


class _SecretReader:
    async def analyze(self, image: bytes, content_type: str) -> ImageAnalysis:
        return ImageAnalysis(ocr_lines=(SECRET_TEXT,), tags=(Tag("receipt", 0.9),), caption=None)


class _Exploding:
    async def analyze(self, image: bytes, content_type: str) -> ImageAnalysis:
        raise RuntimeError(f"fallo con {SECRET_TEXT} y {image[-24:]!r}")


# --- aislamiento entre usuarios ---------------------------------------------------------------


async def test_otro_usuario_recibe_404_en_todo_y_no_toca_nada(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()["id"]
    await api.thumbnail(att, THUMB)
    mallory = await api.seed_user()
    files_before = api.files()

    attempts = {
        "get": await api.get(f"/attachments/{att}", mallory),
        "get_thumb": await api.get(f"/attachments/{att}/thumbnail", mallory),
        "put_thumb": await api.thumbnail(att, THUMB, mallory),
        "delete": await api.delete(att, mallory),
        "list": await api.get(f"/transactions/{tx}/attachments", mallory),
        "upload_to_foreign_tx": await api.upload(tx, JPEG, user=mallory),
    }
    for name, res in attempts.items():
        assert res.status_code == 404, name  # nunca 403: no revela que existe
    assert api.files() == files_before
    row = await api.row(att)
    assert row is not None and row["deleted_at"] is None
    assert (await api.get(f"/attachments/{att}")).content == JPEG  # el dueño sigue viéndola


async def test_el_404_de_lo_ajeno_es_identico_al_de_lo_inexistente(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()["id"]
    mallory = await api.seed_user()
    ghost = uuid.uuid4()
    for make in (
        lambda i, u: api.get(f"/attachments/{i}", u),
        lambda i, u: api.get(f"/attachments/{i}/thumbnail", u),
        lambda i, u: api.thumbnail(i, THUMB, u),
        lambda i, u: api.delete(i, u),
    ):
        foreign, missing = await make(att, mallory), await make(ghost, mallory)
        assert (foreign.status_code, foreign.json()) == (missing.status_code, missing.json())
    foreign_list = await api.get(f"/transactions/{tx}/attachments", mallory)
    missing_list = await api.get(f"/transactions/{ghost}/attachments", mallory)
    assert foreign_list.json() == missing_list.json()


async def test_la_busqueda_solo_ve_las_fotos_del_usuario(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    await api.upload(tx, JPEG)
    mallory = await api.seed_user()
    assert (await api.search("pizza", mallory)).json() == []
    mallory_tx = await api.seed_transaction(mallory)
    mine = (await api.upload(mallory_tx, JPEG, user=mallory)).json()["id"]
    assert [h["attachment_id"] for h in (await api.search("pizza", mallory)).json()] == [mine]


async def test_el_dueno_sale_del_token_nunca_del_cliente(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    mallory = await api.seed_user()
    res = await api.client.post(
        f"/transactions/{tx}/attachments?user_id={mallory}",
        content=JPEG,
        headers=api.headers(**{"Content-Type": "image/jpeg", "X-Attachment-Id": str(uuid.uuid4())}),
    )
    assert res.status_code == 201
    row = await api.row(res.json()["id"])
    assert row is not None and row["user_id"] == api.user
    assert all(f.startswith(f"{api.user}/") for f in api.files())


async def test_las_respuestas_no_exponen_claves_ni_texto_indexado(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    res = await api.upload(tx, JPEG)
    listing = await api.get(f"/transactions/{tx}/attachments")
    for body in (res.text, listing.text, (await api.search("pizza")).text):
        for forbidden in ("storage_key", "thumb_key", "search_text", "user_id", ".img", "food"):
            assert forbidden not in body, forbidden
    spec = (await api.client.get("/openapi.json")).json()
    assert set(spec["components"]["schemas"]["AttachmentOut"]["properties"]) == {
        "id",
        "transaction_id",
        "content_type",
        "size_bytes",
        "indexed",
        "has_thumbnail",
        "created_at",
    }
    committed = json.loads((BACKEND / "openapi.json").read_text(encoding="utf-8"))
    assert "search_text" not in json.dumps(committed)


# --- entradas hostiles ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        (b"%PDF-1.7 soy un pdf", "image/jpeg"),
        (b"<script>alert(1)</script>", "image/png"),
        (b"MZ\x90\x00 ejecutable", "image/webp"),
        (b"GIF89a....", "image/jpeg"),
        (PNG, "image/jpeg"),
        (b"\x00" * 64, "image/jpeg"),
    ],
)
async def test_bytes_falsos_con_cabecera_de_imagen_son_415(
    api: AttachmentsApi, data: bytes, content_type: str
) -> None:
    tx = await api.seed_transaction()
    res = await api.client.post(
        f"/transactions/{tx}/attachments",
        content=data,
        headers=api.headers(
            **{
                "Content-Type": content_type,
                "X-Attachment-Id": str(uuid.uuid4()),
                "Content-Disposition": 'attachment; filename="recibo.jpg"',
            }
        ),
    )
    assert res.status_code == 415 and res.json()["code"] == "UNSUPPORTED_ATTACHMENT"
    assert api.files() == []


async def test_tope_de_tamano_con_content_length_y_en_trozos(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    declared = await api.client.post(
        f"/transactions/{tx}/attachments",
        content=JPEG,
        headers=api.headers(
            **{
                "Content-Type": "image/jpeg",
                "X-Attachment-Id": str(uuid.uuid4()),
                "Content-Length": str(MAX_BYTES + 1),
            }
        ),
    )
    assert declared.status_code == 413

    async def chunks():  # type: ignore[no-untyped-def]
        for _ in range(10):
            yield JPEG + b"\x00" * MAX_BYTES

    streamed = await api.client.post(
        f"/transactions/{tx}/attachments",
        content=chunks(),
        headers=api.headers(**{"Content-Type": "image/jpeg", "X-Attachment-Id": str(uuid.uuid4())}),
    )
    assert streamed.status_code == 413
    assert api.files() == []


async def test_tope_por_movimiento_y_no_se_salta_con_ids_nuevos(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    for _ in range(PER_TRANSACTION):
        await api.upload(tx, JPEG)
    for _ in range(3):
        assert (await api.upload(tx, JPEG)).status_code == 422
    assert len(api.files()) == PER_TRANSACTION


@pytest.mark.parametrize(
    "hostile",
    ["../../etc/passwd", "..%2f..%2fetc%2fpasswd", "/etc/passwd", "a/../../b", "x" * 300, "\x00"],
    ids=["dotdot", "dotdot-encoded", "absolute", "inner-dotdot", "long", "nul"],
)
async def test_rutas_hostiles_en_cualquier_campo_no_escapan_de_la_carpeta(
    api: AttachmentsApi, hostile: str, tmp_path: Path
) -> None:
    tx = await api.seed_transaction()
    outside_before = _names(tmp_path)
    # En la cabecera del id de la foto, en el tipo, en el nombre de archivo y en las rutas.
    res = await api.client.post(
        f"/transactions/{tx}/attachments",
        content=JPEG,
        headers=api.headers(
            **{
                "Content-Type": "image/jpeg",
                "X-Attachment-Id": hostile.replace("\x00", "%00"),
                "Content-Disposition": f'attachment; filename="{hostile.replace(chr(0), "")}"',
            }
        ),
    )
    assert res.status_code == 422
    base = f"/attachments/{hostile}".replace("\x00", "%00")
    for call, path in (
        (api.client.get, base),
        (api.client.get, f"{base}/thumbnail"),
        (api.client.delete, base),
    ):
        res = await call(path, headers=api.headers())
        assert res.status_code in (404, 422), path
    res = await api.client.get(
        f"/transactions/{hostile.replace(chr(0), '')}/attachments", headers=api.headers()
    )
    assert res.status_code in (404, 422)
    assert api.files() == []
    assert _names(tmp_path) == outside_before  # nada fuera del almacén


async def test_el_nombre_del_archivo_del_cliente_no_se_usa(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att_id = uuid.uuid4()
    res = await api.client.post(
        f"/transactions/{tx}/attachments",
        content=JPEG,
        headers=api.headers(
            **{
                "Content-Type": "image/jpeg",
                "X-Attachment-Id": str(att_id),
                "Content-Disposition": 'attachment; filename="../../../recibo-de-ana.jpg"',
            }
        ),
    )
    assert res.status_code == 201
    assert api.files() == [f"{api.user}/{att_id}.img"]


async def test_borrar_elimina_el_archivo_del_disco_de_verdad(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()["id"]
    await api.thumbnail(att, THUMB)
    paths = [api.root / f for f in api.files()]
    assert len(paths) == 2 and all(p.exists() for p in paths)
    assert (await api.delete(att)).status_code == 204
    assert not any(p.exists() for p in paths)
    assert api.files() == []


async def test_el_dueno_no_puede_ver_fotos_de_un_movimiento_eliminado(api: AttachmentsApi) -> None:
    tx = await api.seed_transaction()
    att = (await api.upload(tx, JPEG)).json()["id"]
    await api.delete_transaction(tx)
    assert (await api.get(f"/attachments/{att}")).status_code == 404
    assert api.files() == []


# --- secretos y logs --------------------------------------------------------------------------


async def test_los_logs_no_traen_texto_leido_ni_bytes_de_la_imagen(
    api: AttachmentsApi, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    tx = await api.seed_transaction()
    api.use_analyzer(lambda: _SecretReader())
    image = JPEG + IMAGE_MARK
    ok = await api.upload(tx, image)
    att = ok.json()["id"]
    await api.thumbnail(att, THUMB + IMAGE_MARK)
    await api.get(f"/attachments/{att}")
    await api.get(f"/attachments/{att}/thumbnail")
    await api.get(f"/transactions/{tx}/attachments")
    found = await api.search("titular secreto")
    assert [h["attachment_id"] for h in found.json()] == [att]  # el texto sí se indexó
    api.use_analyzer(lambda: _Exploding())
    failed = await api.upload(tx, image)  # Azure explota con el texto en el mensaje
    assert failed.status_code == 201 and failed.json()["indexed"] is False
    await api.search("zzz-sin-resultados")
    await api.delete(att)
    await api.upload(tx, b"%PDF" + IMAGE_MARK)  # rechazada
    assert caplog.records, "la prueba debe capturar algún log"
    assert SECRET_TEXT not in caplog.text and "123-456" not in caplog.text
    assert IMAGE_MARK.decode() not in caplog.text and "MARCA-UNICA" not in caplog.text
    assert "RuntimeError" in caplog.text  # sí queda el tipo del error, sin su mensaje


def test_el_repr_de_las_entidades_no_imprime_texto_ni_claves() -> None:
    a = Attachment(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        transaction_id=uuid.uuid4(),
        content_type="image/jpeg",
        size_bytes=1,
        storage_key="CLAVE-INTERNA",
        created_at=FakeClock().now(),
        thumb_key="MINIATURA-INTERNA",
        search_text=SECRET_TEXT.lower(),
    )
    for shown in (repr(a), str(a), f"{a!r}", repr([a])):
        assert "secreto" not in shown and "INTERNA" not in shown and "123" not in shown


def test_la_carpeta_de_fotos_no_va_a_git_y_el_ejemplo_no_trae_rutas_reales() -> None:
    ignored = (BACKEND.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/backend/attachments/" in ignored
    example = (BACKEND / ".env.example").read_text(encoding="utf-8").splitlines()
    assert not any(line.startswith("ATTACHMENTS_DIR=") for line in example)  # sin valor vacío
    assert "# ATTACHMENTS_DIR=/ruta/absoluta/a/attachments" in example
