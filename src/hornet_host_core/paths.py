"""Safe path handling and atomic file writes for the Host Core."""

from __future__ import annotations

import os
import re
import time
import uuid
from pathlib import Path

LOCK_FILENAME = ".hornet-host.lock"
_MAX_COMPONENT_LENGTH = 120
_INVALID_COMPONENT_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class InvalidNameError(ValueError):
    """Raised when a user-supplied path component is not usable."""


class PathOutsideRoot(ValueError):
    """Raised when a resolved path would escape its configured root."""


class FileBusyError(RuntimeError):
    """Raised when an atomic replace could not complete because a file is busy."""


def sanitize_component(raw: str | None, fallback: str = "") -> str:
    """Apply the legacy Host name cleanup while rejecting path components.

    The original Host replaced Windows-invalid characters and truncated names.
    The Core keeps that behavior for compatibility, but rejects empty/relative
    dot components instead of allowing them to reach path operations.
    """

    name = (raw or "").strip()
    name = _INVALID_COMPONENT_CHARS.sub("_", name)[:_MAX_COMPONENT_LENGTH]
    if not name:
        name = fallback
    if not name or name in (".", ".."):
        raise InvalidNameError("empty or relative path component")
    return name


def sanitize_project_name(raw: str | None, fallback: str = "未命名工程") -> str:
    name = sanitize_component(raw, fallback)
    if name.lower() == LOCK_FILENAME.lower():
        raise InvalidNameError("reserved project name")
    return name


def is_protected_material_name(name: str) -> bool:
    lower = name.lower()
    return lower.endswith(".dhf") or lower == LOCK_FILENAME.lower()


def sanitize_material_name(raw: str | None, fallback: str = "file.bin") -> str:
    name = sanitize_component(raw, fallback)
    if is_protected_material_name(name):
        raise InvalidNameError("protected material name")
    return name


def resolve_under(root: Path, raw: str | Path) -> Path:
    """Resolve *raw* and ensure the result stays under *root*.

    ``Path.resolve`` follows symlinks, so a symlink inside the root that points
    outside is rejected as well.  Both absolute and root-relative inputs are
    accepted for compatibility with existing Host clients.
    """

    text = "" if raw is None else str(raw)
    if not text.strip():
        raise PathOutsideRoot("empty path")
    root_resolved = root.resolve()
    try:
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = root_resolved / candidate
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise PathOutsideRoot("invalid path") from exc
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise PathOutsideRoot("path is outside the configured root") from exc
    return resolved


def _is_busy_replace_error(exc: OSError) -> bool:
    return isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in (5, 32)


def atomic_write_bytes(
    target: Path,
    data: bytes,
    *,
    retries: int = 10,
    retry_delay: float = 0.1,
) -> None:
    """Write *data* completely and replace *target* atomically.

    The temporary file is created in the target directory so the final
    ``os.replace`` remains on the same filesystem.  Windows can briefly reject
    the replace while another process has the destination open; that case is
    retried a bounded number of times.
    """

    target = Path(target)
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        attempts = max(1, retries)
        last_error: OSError | None = None
        for attempt in range(attempts):
            try:
                os.replace(temp, target)
                return
            except OSError as exc:
                if not _is_busy_replace_error(exc):
                    raise
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(retry_delay)
        raise FileBusyError(f"file busy: {target}") from last_error
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass
