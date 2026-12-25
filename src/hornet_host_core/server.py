"""HTTP server for the Hornet Host Core."""

from __future__ import annotations

import hmac
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import HostConfig
from .paths import (
    FileBusyError,
    InvalidNameError,
    PathOutsideRoot,
    atomic_write_bytes,
    resolve_under,
    sanitize_material_name,
    sanitize_project_name,
)
from .version import API_VERSION, HOST_NAME, HOST_VERSION

LOG = logging.getLogger("hornet_host_core.server")

CAPABILITIES = (
    "project.list",
    "project.read",
    "project.save",
    "project.rename",
    "project.delete",
    "project.materials.list",
    "material.save",
    "material.delete",
    "material.read",
    "inbox.list",
    "inbox.import",
    "inbox.open",
)
MATERIAL_KINDS = frozenset({"audio", "midi", "stems", "score"})
AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".aif", ".aiff"}
MIDI_EXTS = {".mid", ".midi"}


class HostHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, server_address, config: HostConfig, token: str) -> None:
        self.config = config
        self.token = token
        self.allowed_origins = config.allowed_origins
        self.mutation_lock = threading.RLock()
        super().__init__(server_address, HostRequestHandler)


class HostRequestHandler(BaseHTTPRequestHandler):
    server_version = f"HornetHostCore/{HOST_VERSION}"
    sys_version = ""

    def log_message(self, fmt: str, *args) -> None:  # noqa: D102
        LOG.info("%s", fmt % args)

    @property
    def config(self) -> HostConfig:
        return self.server.config

    def _send_cors_headers(self) -> None:
        origin = getattr(self, "_cors_origin", None)
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _send_json(
        self,
        payload,
        code: int = 200,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(data)

    def _validate_origin(self) -> bool:
        self._cors_origin = None
        origin = self.headers.get("Origin")
        if not origin:
            return True
        if origin in self.server.allowed_origins:
            self._cors_origin = origin
            return True
        return False

    def _authenticate(self) -> bool:
        header = self.headers.get("Authorization", "")
        scheme, _, supplied = header.partition(" ")
        if scheme.lower() != "bearer" or not supplied:
            return False
        return hmac.compare_digest(supplied.strip(), self.server.token)

    def _require_access(self) -> bool:
        if not self._validate_origin():
            self._send_json({"error": "forbidden_origin"}, 403)
            return False
        if not self._authenticate():
            self._send_json(
                {"error": "unauthorized"},
                401,
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
            return False
        return True

    def _read_body(self) -> bytes | None:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_json({"error": "empty body"}, 400)
            return None
        try:
            length = int(raw_length)
        except (TypeError, ValueError):
            self._send_json({"error": "bad content-length"}, 400)
            return None
        if length <= 0:
            self._send_json({"error": "empty body"}, 400)
            return None
        data = self.rfile.read(length)
        if len(data) != length:
            self._send_json(
                {"error": "incomplete body", "got": len(data), "expected": length},
                400,
            )
            return None
        return data

    def _health_payload(self) -> dict:
        return {
            "ok": True,
            "service": HOST_NAME,
            "host_version": HOST_VERSION,
            "api_version": API_VERSION,
            "capabilities": list(CAPABILITIES),
            "port": self.server.server_port,
            "pid": os.getpid(),
            "time": time.time(),
            "auth_required": True,
            "loopback_only": True,
        }

    def _list_projects(self) -> list[dict]:
        projects_dir = self.config.projects_dir
        if not projects_dir.exists():
            return []
        out: list[dict] = []
        for project_dir in sorted(projects_dir.iterdir()):
            if not project_dir.is_dir():
                continue
            materials = {"audio": [], "midi": [], "stems": [], "score": []}
            for file_path in sorted(project_dir.iterdir()):
                if not file_path.is_file():
                    continue
                extension = file_path.suffix.lower()
                if extension in AUDIO_EXTS:
                    materials["audio"].append(str(file_path))
                elif extension in MIDI_EXTS:
                    materials["midi"].append(str(file_path))
            # Keep the old read-only view of still-existing legacy subfolders.
            for kind in ("audio", "midi", "stems", "score"):
                legacy_dir = project_dir / kind
                if legacy_dir.is_dir():
                    materials[kind].extend(
                        sorted(str(item) for item in legacy_dir.iterdir() if item.is_file())
                    )
            out.append({"name": project_dir.name, "materials": materials})
        return out

    def _list_inbox(self) -> dict:
        inbox_dir = self.config.inbox_dir
        inbox_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for file_path in sorted(inbox_dir.iterdir()):
            if file_path.is_file():
                stat = file_path.stat()
                files.append(
                    {"name": file_path.name, "size": stat.st_size, "mtime": stat.st_mtime}
                )
        return {"ok": True, "dir": str(inbox_dir), "files": files}

    def _open_folder(self, folder: Path) -> None:
        if os.name == "nt":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._cors_origin = None
        if not self._validate_origin() or self._cors_origin is None:
            self._send_json({"error": "forbidden_origin"}, 403)
            return
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _handle(self, method: str, route) -> None:
        self._cors_origin = None
        try:
            if not self._require_access():
                return
            route()
        except InvalidNameError:
            self._send_json({"error": "bad args"}, 400)
        except PathOutsideRoot:
            self._send_json({"error": "forbidden"}, 403)
        except FileBusyError:
            self._send_json({"error": "file busy"}, 503)
        except (BrokenPipeError, ConnectionResetError):
            LOG.warning("%s %s connection closed", method, self.path)
        except Exception:
            LOG.exception("%s %s failed", method, self.path)
            self._send_json({"error": "internal error"}, 500)

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET", self._route_get)

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST", self._route_post)

    def _route_get(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/health":
            self._send_json(self._health_payload())
            return
        if parsed.path == "/projects":
            self._send_json({"projects": self._list_projects()})
            return
        if parsed.path == "/file":
            target = resolve_under(self.config.materials_dir, query.get("path", [""])[0])
            if not target.is_file():
                self._send_json({"error": "not found"}, 404)
                return
            self._send_bytes(target.read_bytes(), "audio/wav")
            return
        if parsed.path == "/inbox":
            self._send_json(self._list_inbox())
            return
        if parsed.path == "/inbox/file":
            raw_name = query.get("name", [""])[0]
            basename = Path(raw_name).name
            if not basename:
                self._send_json({"error": "not found"}, 404)
                return
            target = resolve_under(self.config.inbox_dir, basename)
            if not target.is_file():
                self._send_json({"error": "not found"}, 404)
                return
            self._send_bytes(target.read_bytes(), self._inbox_content_type(target))
            return
        if parsed.path == "/dhf/list":
            self._send_json({"ok": True, "projects": self._list_dhf_projects()})
            return
        if parsed.path == "/dhf/file":
            target = resolve_under(self.config.projects_dir, query.get("path", [""])[0])
            if target.suffix.lower() != ".dhf" or not target.is_file():
                self._send_json({"error": "not found"}, 404)
                return
            self._send_bytes(target.read_bytes(), "application/octet-stream")
            return
        self._send_json({"error": "not found"}, 404)

    def _route_post(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/delete":
            self._delete_material(query)
            return
        if parsed.path == "/save":
            self._save_material(query)
            return
        if parsed.path == "/dhf/save":
            self._save_dhf(query)
            return
        if parsed.path == "/project/rename":
            self._rename_project(query)
            return
        if parsed.path == "/project/delete":
            self._delete_project(query)
            return
        if parsed.path == "/inbox/open":
            self.config.inbox_dir.mkdir(parents=True, exist_ok=True)
            self._open_folder(self.config.inbox_dir)
            self._send_json({"ok": True, "dir": str(self.config.inbox_dir)})
            return
        # Optional-tool routes are intentionally absent from the Core.
        self._send_json({"error": "not found"}, 404)

    def _list_dhf_projects(self) -> list[dict]:
        projects_dir = self.config.projects_dir
        if not projects_dir.exists():
            return []
        out: list[dict] = []
        for file_path in sorted(projects_dir.glob("*.dhf")):
            stat = file_path.stat()
            out.append(
                {
                    "name": file_path.stem,
                    "project": "",
                    "path": str(file_path),
                    "mtime": stat.st_mtime,
                    "size": stat.st_size,
                }
            )
        for project_dir in sorted(projects_dir.iterdir()):
            if not project_dir.is_dir():
                continue
            for file_path in sorted(project_dir.glob("*.dhf")):
                stat = file_path.stat()
                out.append(
                    {
                        "name": file_path.stem,
                        "project": project_dir.name,
                        "path": str(file_path),
                        "mtime": stat.st_mtime,
                        "size": stat.st_size,
                    }
                )
        out.sort(key=lambda item: -item["mtime"])
        return out

    @staticmethod
    def _inbox_content_type(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix in MIDI_EXTS:
            return "audio/midi"
        if suffix == ".mp3":
            return "audio/mpeg"
        if suffix == ".wav":
            return "audio/wav"
        if suffix == ".flac":
            return "audio/flac"
        if suffix == ".ogg":
            return "audio/ogg"
        if suffix in (".m4a", ".aac"):
            return "audio/mp4"
        return "application/octet-stream"

    def _material_project_dir(
        self,
        query: dict,
        *,
        require_name: bool,
        default_kind: str,
    ) -> tuple[Path, str, str]:
        project = sanitize_project_name(query.get("project", ["未命名工程"])[0])
        kind = query.get("kind", [default_kind])[0]
        if kind not in MATERIAL_KINDS:
            raise InvalidNameError("bad material kind")
        fallback = "" if require_name else "file.bin"
        name = sanitize_material_name(query.get("name", [""])[0], fallback=fallback)
        return resolve_under(self.config.projects_dir, project), kind, name

    def _delete_material(self, query: dict) -> None:
        project_dir, kind, name = self._material_project_dir(
            query,
            require_name=True,
            default_kind="audio",
        )
        targets = [
            resolve_under(project_dir, name),
            resolve_under(project_dir, Path(kind) / name),
        ]
        with self.server.mutation_lock:
            removed = False
            for target in targets:
                if target.is_file():
                    target.unlink()
                    removed = True
        if removed:
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not found"}, 404)

    def _save_material(self, query: dict) -> None:
        project_dir, _kind, name = self._material_project_dir(
            query,
            require_name=False,
            default_kind="midi",
        )
        data = self._read_body()
        if data is None:
            return
        with self.server.mutation_lock:
            project_dir.mkdir(parents=True, exist_ok=True)
            target = resolve_under(project_dir, name)
            atomic_write_bytes(target, data)
        self._send_json({"path": str(target), "bytes": len(data)})

    def _save_dhf(self, query: dict) -> None:
        project = sanitize_project_name(query.get("project", ["未命名工程"])[0])
        data = self._read_body()
        if data is None:
            return
        if (
            len(data) < 22
            or not data.startswith(b"PK\x03\x04")
            or b"PK\x05\x06" not in data[-65557:]
        ):
            self._send_json({"error": "invalid zip"}, 400)
            return
        with self.server.mutation_lock:
            folder = resolve_under(self.config.projects_dir, project)
            folder.mkdir(parents=True, exist_ok=True)
            destination = resolve_under(folder, f"{project}.dhf")
            atomic_write_bytes(destination, data)
        self._send_json(
            {
                "ok": True,
                "name": project,
                "path": str(destination),
                "bytes": len(data),
            }
        )

    def _rename_project(self, query: dict) -> None:
        old = sanitize_project_name(query.get("from", [""])[0], fallback="")
        new = sanitize_project_name(query.get("to", [""])[0], fallback="")
        if old == new:
            self._send_json({"ok": True, "from": old, "to": new})
            return
        source = resolve_under(self.config.projects_dir, old)
        destination = resolve_under(self.config.projects_dir, new)
        with self.server.mutation_lock:
            if destination.exists():
                self._send_json({"error": "target exists"}, 409)
                return
            if source.exists():
                source.rename(destination)
                old_dhf = resolve_under(destination, f"{old}.dhf")
                new_dhf = resolve_under(destination, f"{new}.dhf")
                if old_dhf.is_file():
                    old_dhf.replace(new_dhf)
            top_source = resolve_under(self.config.projects_dir, f"{old}.dhf")
            top_destination = resolve_under(self.config.projects_dir, f"{new}.dhf")
            if top_source.is_file() and not top_destination.exists():
                top_source.replace(top_destination)
        self._send_json({"ok": True, "from": old, "to": new})

    def _delete_project(self, query: dict) -> None:
        name = sanitize_project_name(query.get("name", [""])[0], fallback="")
        target = resolve_under(self.config.projects_dir, name)
        top_dhf = resolve_under(self.config.projects_dir, f"{name}.dhf")
        with self.server.mutation_lock:
            removed = False
            if target.is_dir():
                shutil.rmtree(target)
                removed = True
            if top_dhf.is_file():
                top_dhf.unlink()
                removed = True
        self._send_json({"ok": True, "name": name, "removed": removed})
