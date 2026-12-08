"""Almacén de documentos JSON en disco.

- Escritura atómica (fichero temporal + ``os.replace``): un corte a mitad de
  escritura nunca deja un JSON corrupto.
- Cerrojo exclusivo entre procesos (``flock``/``msvcrt``) para serializar
  transacciones.
- Permisos restrictivos (0700 / 0600): los ficheros contienen datos personales
  y bancarios.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any, cast

DIR_MODE = 0o700
FILE_MODE = 0o600


class JsonDocumentStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, key: PurePosixPath) -> Path:
        if key.is_absolute() or ".." in key.parts:
            raise ValueError(f"Clave de documento no válida: {key}")
        return self.root.joinpath(*key.parts)

    def read(self, key: PurePosixPath) -> dict[str, Any] | None:
        path = self._path(key)
        try:
            with path.open(encoding="utf-8") as fh:
                return cast(dict[str, Any], json.load(fh))
        except FileNotFoundError:
            return None

    def list_keys(self, folder: PurePosixPath) -> list[PurePosixPath]:
        """Claves de los ``*.json`` directamente dentro de ``folder``."""
        directory = self._path(folder)
        if not directory.is_dir():
            return []
        return sorted(folder / p.name for p in directory.glob("*.json") if p.is_file())

    def list_folders(self, folder: PurePosixPath) -> list[PurePosixPath]:
        directory = self._path(folder)
        if not directory.is_dir():
            return []
        return sorted(folder / p.name for p in directory.iterdir() if p.is_dir())

    def write(self, key: PurePosixPath, data: dict[str, Any]) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp_name, FILE_MODE)
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    @contextmanager
    def exclusive_lock(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
        fd = os.open(self.root / ".lock", os.O_RDWR | os.O_CREAT, FILE_MODE)
        try:
            _lock(fd)
            try:
                yield
            finally:
                _unlock(fd)
        finally:
            os.close(fd)


if sys.platform == "win32":  # pragma: no cover - Windows
    import msvcrt

    def _lock(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)

    def _unlock(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX)

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)
