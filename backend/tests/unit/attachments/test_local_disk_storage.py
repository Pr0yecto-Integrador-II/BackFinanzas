"""El almacén en disco: claves seguras, nada fuera de la carpeta, borrado real."""

import os
from pathlib import Path

import pytest

from app.modules.attachments.domain.errors import AttachmentFileMissingError, InvalidStorageKeyError
from app.modules.attachments.infrastructure.local_disk_storage import LocalDiskStorage

KEY = "11111111-1111-1111-1111-111111111111/22222222-2222-2222-2222-222222222222.img"


async def test_guarda_lee_y_borra(tmp_path: Path) -> None:
    storage = LocalDiskStorage(tmp_path / "datos")  # la carpeta se crea sola
    await storage.save(KEY, b"hola")
    assert (tmp_path / "datos" / KEY).read_bytes() == b"hola"
    assert await storage.read(KEY) == b"hola"
    await storage.delete(KEY)
    assert not (tmp_path / "datos" / KEY).exists()  # borrado de verdad
    with pytest.raises(AttachmentFileMissingError):
        await storage.read(KEY)


async def test_guardar_dos_veces_reemplaza_y_no_deja_temporales(tmp_path: Path) -> None:
    storage = LocalDiskStorage(tmp_path)
    await storage.save(KEY, b"uno")
    await storage.save(KEY, b"dos")
    assert await storage.read(KEY) == b"dos"
    assert [p.name for p in (tmp_path / KEY.split("/")[0]).iterdir()] == [KEY.split("/")[1]]


async def test_borrar_lo_inexistente_no_falla(tmp_path: Path) -> None:
    await LocalDiskStorage(tmp_path).delete(KEY)


async def test_permisos_privados(tmp_path: Path) -> None:
    await LocalDiskStorage(tmp_path).save(KEY, b"x")
    assert (tmp_path / KEY).stat().st_mode & 0o777 == 0o600
    assert (tmp_path / KEY.split("/")[0]).stat().st_mode & 0o777 == 0o700


async def test_si_la_escritura_falla_no_queda_el_temporal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: Path, target: object) -> Path:
        raise OSError("disco lleno")

    monkeypatch.setattr(Path, "replace", broken)
    with pytest.raises(OSError):
        await LocalDiskStorage(tmp_path).save(KEY, b"x")
    assert list((tmp_path / KEY.split("/")[0]).iterdir()) == []


@pytest.mark.parametrize(
    "key",
    [
        "../fuera.img",
        "a/../../fuera.img",
        "..",
        ".",
        "/etc/passwd",
        "//etc/passwd",
        "a//b.img",
        "a/",
        "",
        "a\\b.img",
        "a/b\x00.img",
        ".oculto",
        "a/.oculto",
        "a b.img",
        "a/b.img.exe.",
        "ñ.img",
        "a/%2e%2e/b",
        "x" * 101,
    ],
)
async def test_claves_inseguras_se_rechazan_en_todas_las_operaciones(
    tmp_path: Path, key: str
) -> None:
    root = tmp_path / "raiz"
    storage = LocalDiskStorage(root)
    secret = tmp_path / "fuera.img"
    secret.write_bytes(b"secreto")
    for call in (storage.save(key, b"x"), storage.read(key), storage.delete(key)):
        with pytest.raises(InvalidStorageKeyError) as exc:
            await call
        assert exc.value.code == "INVALID_STORAGE_KEY"
    assert secret.read_bytes() == b"secreto"
    assert not root.exists()  # ni siquiera se creó la carpeta


async def test_un_enlace_simbolico_no_saca_la_ruta_de_la_carpeta(tmp_path: Path) -> None:
    root, outside = tmp_path / "raiz", tmp_path / "fuera"
    root.mkdir()
    outside.mkdir()
    (outside / "x.img").write_bytes(b"secreto")
    os.symlink(outside, root / "enlace")
    storage = LocalDiskStorage(root)
    with pytest.raises(InvalidStorageKeyError):
        await storage.read("enlace/x.img")
    with pytest.raises(InvalidStorageKeyError):
        await storage.save("enlace/y.img", b"x")
    with pytest.raises(InvalidStorageKeyError):
        await storage.delete("enlace/x.img")
    assert (outside / "x.img").read_bytes() == b"secreto" and not (outside / "y.img").exists()


async def test_una_clave_que_resuelve_a_la_raiz_se_rechaza(tmp_path: Path) -> None:
    os.symlink(tmp_path, tmp_path / "yo")
    with pytest.raises(InvalidStorageKeyError):
        await LocalDiskStorage(tmp_path).read("yo")
