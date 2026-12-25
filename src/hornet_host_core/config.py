"""Configuration loading and command-line resolution for the Host Core."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlparse

from .version import API_VERSION, HOST_NAME, HOST_VERSION

DEFAULT_PORT = 8320
CONFIG_ENV = "HORNET_HOST_CONFIG"
TOKEN_ENV = "HORNET_HOST_TOKEN"

PATH_ENV_VARS = {
    "projects_dir": "HORNET_HOST_PROJECTS_DIR",
    "inbox_dir": "HORNET_HOST_INBOX_DIR",
    "materials_dir": "HORNET_HOST_MATERIALS_DIR",
    "log_dir": "HORNET_HOST_LOG_DIR",
}
PORT_ENV = "HORNET_HOST_PORT"
ALLOWED_ORIGINS_ENV = "HORNET_HOST_ALLOWED_ORIGINS"
CONFIG_KEYS = {"projects_dir", "inbox_dir", "materials_dir", "log_dir", "port", "allowed_origins"}
_PERCENT_ENV = re.compile(r"%([^%]+)%")


class ConfigError(ValueError):
    """Configuration or command-line input is invalid."""


@dataclass(frozen=True)
class HostConfig:
    projects_dir: Path
    inbox_dir: Path
    materials_dir: Path
    log_dir: Path
    port: int = DEFAULT_PORT
    allowed_origins: tuple[str, ...] = ()

    def ensure_directories(self) -> None:
        for path in (
            self.projects_dir,
            self.inbox_dir,
            self.materials_dir,
            self.log_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def as_public_dict(self) -> dict[str, Any]:
        return {
            "projects_dir": str(self.projects_dir),
            "inbox_dir": str(self.inbox_dir),
            "materials_dir": str(self.materials_dir),
            "log_dir": str(self.log_dir),
            "port": self.port,
            "allowed_origins": list(self.allowed_origins),
        }


def _default_data_dir() -> Path:
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / "Hornet" / "Host"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Hornet" / "Host"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "hornet-host"


def default_config() -> HostConfig:
    data_dir = _default_data_dir()
    return HostConfig(
        projects_dir=Path.home() / "Documents" / "Hornet Projects",
        inbox_dir=data_dir / "inbox",
        materials_dir=data_dir / "out",
        log_dir=data_dir / "logs",
        port=DEFAULT_PORT,
        allowed_origins=(),
    )


def _expand_vars(value: str) -> str:
    expanded = os.path.expanduser(value)
    expanded = os.path.expandvars(expanded)
    # Windows-style %VAR% expansion works on every platform as well.
    expanded = _PERCENT_ENV.sub(
        lambda match: os.environ.get(match.group(1), match.group(0)),
        expanded,
    )
    return os.path.expanduser(expanded)


def _path_from_value(value: Any, base: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError("directory path must be a non-empty string")
    try:
        path = Path(_expand_vars(value))
        if not path.is_absolute():
            path = base / path
        return path.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise ConfigError(f"invalid directory path: {value!r}") from exc


def _validate_port(value: Any) -> int:
    if isinstance(value, bool):
        raise ConfigError("port must be an integer")
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError("port must be an integer") from exc
    if not 0 <= port <= 65535:
        raise ConfigError("port must be between 0 and 65535")
    return port


def _normalize_origin(value: Any) -> str:
    if not isinstance(value, str):
        raise ConfigError("allowed origins must be strings")
    origin = value.strip().rstrip("/")
    if not origin or origin == "*" or origin.lower() == "null":
        raise ConfigError(f"invalid allowed origin: {value!r}")
    parsed = urlparse(origin)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ConfigError(f"allowed origin must use http or https: {value!r}")
    if not parsed.netloc or "@" in parsed.netloc:
        raise ConfigError(f"invalid allowed origin: {value!r}")
    try:
        parsed.port
    except ValueError as exc:
        raise ConfigError(f"invalid allowed origin port: {value!r}") from exc
    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        raise ConfigError(f"allowed origin must not include a path, query, or fragment: {value!r}")
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _normalize_origins(values: Iterable[Any]) -> tuple[str, ...]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = _normalize_origin(value)
        if normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return tuple(result)


def _read_config_file(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read config file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("config file must contain a JSON object")
    unknown = sorted(set(data) - CONFIG_KEYS)
    if unknown:
        raise ConfigError(f"unknown config keys: {', '.join(unknown)}")
    return data


def _version_text() -> str:
    return f"{HOST_NAME} {HOST_VERSION} (API {API_VERSION})"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=HOST_NAME,
        description=(
            "Hornet Host Core: local project-file service. "
            "The server always binds to loopback only."
        ),
    )
    parser.add_argument(
        "--config",
        type=Path,
        help=f"JSON configuration file (default: ${CONFIG_ENV} if set)",
    )
    parser.add_argument("--projects-dir", help="project directory")
    parser.add_argument("--inbox-dir", help="inbox directory")
    parser.add_argument("--materials-dir", help="material/output directory")
    parser.add_argument("--log-dir", help="log directory")
    parser.add_argument("--port", type=int, help=f"loopback port (default: {DEFAULT_PORT})")
    parser.add_argument(
        "--allowed-origin",
        action="append",
        dest="allowed_origins",
        default=None,
        metavar="ORIGIN",
        help="allowed browser origin; may be repeated",
    )
    parser.add_argument(
        "--token",
        help=(
            "per-launch bearer token; prefer the HORNET_HOST_TOKEN environment "
            "variable because command lines can be visible to other processes"
        ),
    )
    parser.add_argument(
        "--print-config",
        action="store_true",
        help="print effective non-secret configuration as JSON and exit",
    )
    parser.add_argument("--version", action="version", version=_version_text())
    return parser


def load_config(args: argparse.Namespace) -> HostConfig:
    defaults = default_config()
    values: dict[str, Any] = {
        "projects_dir": defaults.projects_dir,
        "inbox_dir": defaults.inbox_dir,
        "materials_dir": defaults.materials_dir,
        "log_dir": defaults.log_dir,
        "port": defaults.port,
        "allowed_origins": defaults.allowed_origins,
    }

    config_value = getattr(args, "config", None) or os.environ.get(CONFIG_ENV)
    if config_value:
        config_path = Path(_expand_vars(str(config_value)))
        if not config_path.is_absolute():
            config_path = Path.cwd() / config_path
        config_path = config_path.resolve()
        data = _read_config_file(config_path)
        for key in PATH_ENV_VARS:
            if key in data:
                values[key] = _path_from_value(data[key], config_path.parent)
        if "port" in data:
            values["port"] = _validate_port(data["port"])
        if "allowed_origins" in data:
            origins = data["allowed_origins"]
            if not isinstance(origins, list):
                raise ConfigError("allowed_origins must be a JSON array")
            values["allowed_origins"] = _normalize_origins(origins)

    cwd = Path.cwd()
    for key, env_name in PATH_ENV_VARS.items():
        if env_name in os.environ and os.environ[env_name].strip():
            values[key] = _path_from_value(os.environ[env_name], cwd)
    if os.environ.get(PORT_ENV, "").strip():
        values["port"] = _validate_port(os.environ[PORT_ENV])
    if ALLOWED_ORIGINS_ENV in os.environ:
        raw_origins = [
            item.strip()
            for item in os.environ.get(ALLOWED_ORIGINS_ENV, "").split(",")
            if item.strip()
        ]
        values["allowed_origins"] = _normalize_origins(raw_origins)

    for key in PATH_ENV_VARS:
        raw = getattr(args, key, None)
        if raw is not None:
            values[key] = _path_from_value(raw, cwd)
    if getattr(args, "port", None) is not None:
        values["port"] = _validate_port(args.port)
    if getattr(args, "allowed_origins", None) is not None:
        values["allowed_origins"] = _normalize_origins(args.allowed_origins)

    return HostConfig(
        projects_dir=values["projects_dir"],
        inbox_dir=values["inbox_dir"],
        materials_dir=values["materials_dir"],
        log_dir=values["log_dir"],
        port=values["port"],
        allowed_origins=values["allowed_origins"],
    )


def resolve_token(
    args: argparse.Namespace,
    environ: Mapping[str, str] | None = None,
) -> tuple[str, bool]:
    env = os.environ if environ is None else environ
    candidate = getattr(args, "token", None)
    if not candidate:
        candidate = env.get(TOKEN_ENV)
    if candidate and candidate.strip():
        return candidate.strip(), False
    return secrets.token_urlsafe(32), True
