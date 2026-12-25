from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hornet_host_core.config import (
    ConfigError,
    build_parser,
    load_config,
    resolve_token,
)


class ConfigTestCase(unittest.TestCase):
    def test_config_file_relative_paths_and_origin_normalization(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hornet-host-config-test-") as temp:
            root = Path(temp)
            config_dir = root / "config"
            config_dir.mkdir()
            config_path = config_dir / "host.json"
            config_path.write_text(
                json.dumps(
                    {
                        "projects_dir": "projects",
                        "inbox_dir": "inbox",
                        "materials_dir": "out",
                        "log_dir": "logs",
                        "port": 9010,
                        "allowed_origins": [
                            "http://127.0.0.1:3000/",
                            "HTTP://LOCALHOST:3000",
                        ],
                    }
                ),
                encoding="utf-8",
            )
            parser = build_parser()
            clean_env = {
                key: value
                for key, value in os.environ.items()
                if not key.startswith("HORNET_HOST_")
            }
            clean_env["HORNET_HOST_CONFIG"] = str(config_path)
            with patch.dict(os.environ, clean_env, clear=True):
                args = parser.parse_args([])
                config = load_config(args)

            self.assertEqual(config.projects_dir, (config_dir / "projects").resolve())
            self.assertEqual(config.inbox_dir, (config_dir / "inbox").resolve())
            self.assertEqual(config.materials_dir, (config_dir / "out").resolve())
            self.assertEqual(config.log_dir, (config_dir / "logs").resolve())
            self.assertEqual(config.port, 9010)
            self.assertEqual(
                config.allowed_origins,
                ("http://127.0.0.1:3000", "http://localhost:3000"),
            )

    def test_environment_and_cli_override_config_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hornet-host-config-test-") as temp:
            root = Path(temp)
            config_path = root / "host.json"
            config_path.write_text(
                json.dumps(
                    {
                        "projects_dir": "from-config",
                        "inbox_dir": "config-inbox",
                        "materials_dir": "config-out",
                        "log_dir": "config-logs",
                        "port": 9010,
                        "allowed_origins": ["http://127.0.0.1:3000"],
                    }
                ),
                encoding="utf-8",
            )
            parser = build_parser()
            args = parser.parse_args(
                [
                    "--config",
                    str(config_path),
                    "--projects-dir",
                    "from-cli",
                    "--port",
                    "9012",
                    "--allowed-origin",
                    "https://hornet.example.test",
                ]
            )
            clean_env = {
                key: value
                for key, value in os.environ.items()
                if not key.startswith("HORNET_HOST_")
            }
            clean_env.update(
                {
                    "HORNET_HOST_PROJECTS_DIR": "from-env",
                    "HORNET_HOST_PORT": "9011",
                    "HORNET_HOST_ALLOWED_ORIGINS": "http://127.0.0.1:3000,http://localhost:3000",
                }
            )
            with patch.dict(os.environ, clean_env, clear=True):
                config = load_config(args)

            self.assertEqual(config.projects_dir, (Path.cwd() / "from-cli").resolve())
            self.assertEqual(config.inbox_dir, (root / "config-inbox").resolve())
            self.assertEqual(config.port, 9012)
            self.assertEqual(config.allowed_origins, ("https://hornet.example.test",))

    def test_invalid_config_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hornet-host-config-test-") as temp:
            root = Path(temp)
            config_path = root / "host.json"
            config_path.write_text(
                json.dumps({"port": 9010, "not_a_setting": True}),
                encoding="utf-8",
            )
            parser = build_parser()
            args = parser.parse_args(["--config", str(config_path)])
            with self.assertRaises(ConfigError):
                load_config(args)

            config_path.write_text(
                json.dumps({"allowed_origins": ["*"]}),
                encoding="utf-8",
            )
            args = parser.parse_args(["--config", str(config_path)])
            with self.assertRaises(ConfigError):
                load_config(args)

    def test_token_precedence_and_generation(self) -> None:
        parser = build_parser()
        cli_token = parser.parse_args(["--token", "from-cli"])
        self.assertEqual(resolve_token(cli_token, {"HORNET_HOST_TOKEN": "from-env"}), ("from-cli", False))
        env_token = parser.parse_args([])
        self.assertEqual(resolve_token(env_token, {"HORNET_HOST_TOKEN": "from-env"}), ("from-env", False))
        generated, was_generated = resolve_token(env_token, {})
        self.assertTrue(was_generated)
        self.assertGreaterEqual(len(generated), 32)


if __name__ == "__main__":
    unittest.main()
