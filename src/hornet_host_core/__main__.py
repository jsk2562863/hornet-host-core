"""Command-line entry point for the Hornet Host Core executable."""

from __future__ import annotations

import json
import logging
import sys

from .config import (
    ConfigError,
    build_parser,
    load_config,
    resolve_token,
)
from .locking import AlreadyRunningError
from .logging_setup import configure_logging
from .runtime import HostRuntime
from .version import API_VERSION, HOST_VERSION


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = load_config(args)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    if args.print_config:
        print(json.dumps(config.as_public_dict(), ensure_ascii=False, indent=2))
        return 0

    try:
        token, generated_token = resolve_token(args)
        configure_logging(config.log_dir)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"cannot configure logging: {exc}", file=sys.stderr)
        return 2

    logger = logging.getLogger("hornet_host_core")
    runtime = HostRuntime(config, token)
    try:
        runtime.start()
    except AlreadyRunningError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"cannot start Host Core listener: {exc}", file=sys.stderr)
        return 2

    logger.info(
        "started %s %s api=%s port=%s projects=%s inbox=%s materials=%s log_dir=%s",
        "Hornet Host Core",
        HOST_VERSION,
        API_VERSION,
        runtime.port,
        config.projects_dir,
        config.inbox_dir,
        config.materials_dir,
        config.log_dir,
    )
    print(
        f"Hornet Host Core {HOST_VERSION} (API {API_VERSION}) listening on "
        f"http://127.0.0.1:{runtime.port}",
        flush=True,
    )
    print(f"Projects directory: {config.projects_dir}", flush=True)
    if generated_token:
        # Deliberately not written to the persistent log file.
        print(f"Per-launch bearer token: {token}", file=sys.stderr, flush=True)

    try:
        runtime.wait()
    except KeyboardInterrupt:
        print("Stopping...", file=sys.stderr)
    finally:
        runtime.stop()
        logger.info("stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
