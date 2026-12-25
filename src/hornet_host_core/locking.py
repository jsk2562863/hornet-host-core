"""Single-instance protection for a configured project directory."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from .paths import LOCK_FILENAME

_registry_lock = threading.Lock()
_held_paths: set[Path] = set()


class AlreadyRunningError(RuntimeError):
    """Raised when another Host Core process owns the same project directory."""


def _lock_file(handle) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_file(handle) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class ProjectDirectoryLock:
    """Hold an OS-backed lock for a project directory.

    The lock file remains in place after shutdown; that is intentional.  The
    OS lock, not file existence, is authoritative, so a stale file after a
    crash does not block the next launch.
    """

    def __init__(self, projects_dir: Path) -> None:
        resolved_dir = projects_dir.resolve()
        self.path = resolved_dir / LOCK_FILENAME
        self._handle = None

    def acquire(self) -> "ProjectDirectoryLock":
        with _registry_lock:
            if self.path in _held_paths:
                raise AlreadyRunningError(
                    f"another Host Core instance is already using {self.path.parent}"
                )
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = self.path.open("a+b")
            try:
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                _lock_file(handle)
            except OSError as exc:
                handle.close()
                raise AlreadyRunningError(
                    f"another Host Core instance is already using {self.path.parent}"
                ) from exc
            _held_paths.add(self.path)
            self._handle = handle
        return self

    def release(self) -> None:
        handle = self._handle
        if handle is None:
            return
        self._handle = None
        try:
            try:
                _unlock_file(handle)
            except OSError:
                pass
        finally:
            try:
                handle.close()
            finally:
                with _registry_lock:
                    _held_paths.discard(self.path)

    def __enter__(self) -> "ProjectDirectoryLock":
        return self.acquire()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()
