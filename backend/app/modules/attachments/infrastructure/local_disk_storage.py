import asyncio
import os
import re
import uuid
from pathlib import Path

from app.modules.attachments.domain.errors import AttachmentFileMissingError, InvalidStorageKeyError

_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*(\.[A-Za-z0-9]+)?$")
MAX_KEY_LENGTH = 100


class LocalDiskStorage:
    """Guarda los archivos en una carpeta del servidor. Sin conexión a nada externo.

    Las claves son rutas relativas hechas de UUIDs (`<usuario>/<foto>.img`): nunca el nombre del
    cliente. Aun así se validan: sin `..`, sin rutas absolutas, sin símbolos, y la ruta resuelta
    (siguiendo enlaces simbólicos) debe quedar dentro de la carpeta raíz. Las operaciones de
    disco corren en un hilo para no bloquear el bucle de eventos.
    """

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    async def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        await asyncio.to_thread(self._write, path, data)

    async def read(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except FileNotFoundError:
            raise AttachmentFileMissingError from None

    async def delete(self, key: str) -> None:
        path = self._path(key)
        await asyncio.to_thread(path.unlink, missing_ok=True)

    def _path(self, key: str) -> Path:
        segments = key.split("/")
        if not key or len(key) > MAX_KEY_LENGTH or not all(_SEGMENT.fullmatch(s) for s in segments):
            raise InvalidStorageKeyError
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root) or path == self._root:
            raise InvalidStorageKeyError
        return path

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Se escribe a un temporal y se renombra: nunca queda un archivo a medias.
        tmp = path.with_name(f".{uuid.uuid4().hex}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            tmp.replace(path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
