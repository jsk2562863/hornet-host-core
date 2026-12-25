"""Lifecycle wrapper for a Host Core server."""

from __future__ import annotations

import logging
import threading

from .config import HostConfig
from .locking import ProjectDirectoryLock
from .server import HostHTTPServer

LOG = logging.getLogger("hornet_host_core.runtime")
LOOPBACK_HOST = "127.0.0.1"


class HostRuntime:
    """Acquire the project-directory lock and run the HTTP server.

    The server always binds to the loopback address.  The runtime is suitable
    for both the CLI entry point and tests that start a temporary instance on
    an ephemeral port.
    """

    def __init__(self, config: HostConfig, token: str) -> None:
        if not token:
            raise ValueError("a per-launch authentication token is required")
        self.config = config
        self._token = token
        self._lock = ProjectDirectoryLock(config.projects_dir)
        self._server: HostHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("Host runtime has not started")
        return self._server.server_port

    def start(self) -> "HostRuntime":
        self.config.ensure_directories()
        self._lock.acquire()
        try:
            self._server = HostHTTPServer(
                (LOOPBACK_HOST, self.config.port),
                self.config,
                self._token,
            )
        except Exception:
            self._lock.release()
            raise
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="hornet-host-core",
            daemon=True,
        )
        self._thread.start()
        LOG.info(
            "Host Core listening on http://%s:%s",
            LOOPBACK_HOST,
            self._server.server_port,
        )
        return self

    def wait(self) -> None:
        if self._thread is not None:
            self._thread.join()

    def stop(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            server.shutdown()
            server.server_close()
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(timeout=5)
        self._lock.release()

    def __enter__(self) -> "HostRuntime":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()
