from __future__ import annotations

import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import quote

from hornet_host_core.config import HostConfig
from hornet_host_core.locking import AlreadyRunningError
from hornet_host_core.runtime import HostRuntime
from hornet_host_core.version import API_VERSION, HOST_VERSION

TOKEN = "test-only-token"
ALLOWED_ORIGIN = "http://127.0.0.1:3000"


def make_dhf(extra: bytes = b"") -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("project.json", json.dumps({"name": "Demo"}))
        if extra:
            archive.writestr("extra.bin", extra)
    return stream.getvalue()


class HostCoreTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="hornet-host-core-test-")
        root = Path(self.temp.name)
        self.projects = root / "projects"
        self.inbox = root / "inbox"
        self.materials = root / "out"
        self.logs = root / "logs"
        self.config = HostConfig(
            projects_dir=self.projects,
            inbox_dir=self.inbox,
            materials_dir=self.materials,
            log_dir=self.logs,
            port=0,
            allowed_origins=(ALLOWED_ORIGIN,),
        )
        self.runtime = HostRuntime(self.config, TOKEN).start()
        self.port = self.runtime.port

    def tearDown(self) -> None:
        self.runtime.stop()
        self.temp.cleanup()

    def request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        token: str | None = TOKEN,
        origin: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes, dict[str, str]]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        request_headers = dict(headers or {})
        if token is not None:
            request_headers["Authorization"] = f"Bearer {token}"
        if origin is not None:
            request_headers["Origin"] = origin
        if body is not None:
            request_headers["Content-Length"] = str(len(body))
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        payload = response.read()
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        status = response.status
        connection.close()
        return status, payload, response_headers

    def test_health_requires_token_and_reports_version_and_capabilities(self) -> None:
        status, _, _ = self.request("GET", "/health", token=None)
        self.assertEqual(status, 401)
        status, _, _ = self.request("GET", "/health", token="wrong-token")
        self.assertEqual(status, 401)

        status, payload, _ = self.request("GET", "/health")
        self.assertEqual(status, 200)
        health = json.loads(payload)
        self.assertTrue(health["ok"])
        self.assertEqual(health["host_version"], HOST_VERSION)
        self.assertEqual(health["api_version"], API_VERSION)
        self.assertEqual(health["port"], self.port)
        self.assertTrue(health["auth_required"])
        self.assertTrue(health["loopback_only"])
        self.assertIn("project.list", health["capabilities"])
        self.assertIn("project.save", health["capabilities"])
        self.assertNotIn("tools.demucs", health["capabilities"])
        self.assertNotIn("tools.muscriptor", health["capabilities"])

    def test_origin_validation_and_cors_preflight(self) -> None:
        status, _, _ = self.request(
            "GET",
            "/health",
            origin="http://evil.example",
        )
        self.assertEqual(status, 403)

        status, _, headers = self.request("GET", "/health", origin=ALLOWED_ORIGIN)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("access-control-allow-origin"), ALLOWED_ORIGIN)

        status, _, headers = self.request(
            "OPTIONS",
            "/health",
            token=None,
            origin=ALLOWED_ORIGIN,
        )
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("access-control-allow-origin"), ALLOWED_ORIGIN)
        self.assertIn("Authorization", headers.get("access-control-allow-headers", ""))

        status, _, _ = self.request(
            "OPTIONS",
            "/health",
            token=None,
            origin="http://evil.example",
        )
        self.assertEqual(status, 403)

    def test_destructive_operations_reject_missing_or_wrong_tokens(self) -> None:
        self.assertEqual(
            self.request("POST", "/dhf/save?project=Protected", body=make_dhf())[0],
            200,
        )
        project_dir = self.projects / "Protected"
        self.assertTrue(project_dir.is_dir())

        status, _, _ = self.request(
            "POST",
            "/project/delete?name=Protected",
            token=None,
        )
        self.assertEqual(status, 401)
        self.assertTrue(project_dir.is_dir())

        status, _, _ = self.request(
            "POST",
            "/project/delete?name=Protected",
            token="wrong-token",
        )
        self.assertEqual(status, 401)
        self.assertTrue(project_dir.is_dir())

        status, _, _ = self.request(
            "POST",
            "/delete?project=Protected&kind=audio&name=Protected.dhf",
            token=None,
        )
        self.assertEqual(status, 401)
        self.assertTrue((project_dir / "Protected.dhf").is_file())

    def test_project_save_list_read_overwrite_and_invalid_zip(self) -> None:
        first = make_dhf()
        status, _, _ = self.request(
            "POST",
            "/dhf/save?project=Demo",
            body=first,
        )
        self.assertEqual(status, 200)
        project_file = self.projects / "Demo" / "Demo.dhf"
        self.assertEqual(project_file.read_bytes(), first)

        status, payload, _ = self.request("GET", "/dhf/list")
        self.assertEqual(status, 200)
        projects = json.loads(payload)["projects"]
        self.assertEqual(projects[0]["name"], "Demo")
        self.assertEqual(projects[0]["project"], "Demo")

        status, payload, _ = self.request(
            "GET",
            "/dhf/file?path=" + quote(str(project_file)),
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, first)

        # An invalid replacement must leave the previous project untouched.
        status, _, _ = self.request(
            "POST",
            "/dhf/save?project=Demo",
            body=b"not a zip",
        )
        self.assertEqual(status, 400)
        self.assertEqual(project_file.read_bytes(), first)

        second = make_dhf(extra=b"second")
        status, _, _ = self.request(
            "POST",
            "/dhf/save?project=Demo",
            body=second,
        )
        self.assertEqual(status, 200)
        self.assertEqual(project_file.read_bytes(), second)
        self.assertEqual(list(project_file.parent.glob(".*.tmp")), [])

    def test_material_save_delete_and_protected_names(self) -> None:
        status, _, _ = self.request("POST", "/dhf/save?project=Demo", body=make_dhf())
        self.assertEqual(status, 200)
        project_file = self.projects / "Demo" / "Demo.dhf"
        original_project = project_file.read_bytes()

        status, payload, _ = self.request(
            "POST",
            "/save?project=Demo&kind=audio&name=clip.wav",
            body=b"audio-data",
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["bytes"], len(b"audio-data"))
        material = self.projects / "Demo" / "clip.wav"
        self.assertEqual(material.read_bytes(), b"audio-data")

        status, payload, _ = self.request("GET", "/projects")
        self.assertEqual(status, 200)
        materials = json.loads(payload)["projects"][0]["materials"]
        self.assertIn(str(material), materials["audio"])

        status, _, _ = self.request(
            "POST",
            "/save?project=Demo&kind=audio&name=Demo.dhf",
            body=b"must-not-overwrite",
        )
        self.assertEqual(status, 400)
        self.assertEqual(project_file.read_bytes(), original_project)

        status, _, _ = self.request(
            "POST",
            "/delete?project=Demo&kind=audio&name=Demo.dhf",
        )
        self.assertEqual(status, 400)
        self.assertTrue(project_file.is_file())

        status, _, _ = self.request(
            "POST",
            "/delete?project=Demo&kind=audio&name=clip.wav",
        )
        self.assertEqual(status, 200)
        self.assertFalse(material.exists())

    def test_project_rename_and_delete(self) -> None:
        self.assertEqual(
            self.request("POST", "/dhf/save?project=Demo", body=make_dhf())[0],
            200,
        )
        status, _, _ = self.request(
            "POST",
            "/project/rename?from=Demo&to=Renamed",
        )
        self.assertEqual(status, 200)
        self.assertFalse((self.projects / "Demo").exists())
        self.assertTrue((self.projects / "Renamed" / "Renamed.dhf").is_file())

        status, _, _ = self.request(
            "POST",
            "/project/delete?name=Renamed",
        )
        self.assertEqual(status, 200)
        self.assertFalse((self.projects / "Renamed").exists())

    def test_inbox_listing_and_import(self) -> None:
        self.inbox.mkdir(parents=True, exist_ok=True)
        (self.inbox / "clip.wav").write_bytes(b"inbox-audio")
        (self.inbox / "notes.txt").write_text("not an import candidate", encoding="utf-8")

        status, payload, _ = self.request("GET", "/inbox")
        self.assertEqual(status, 200)
        files = json.loads(payload)["files"]
        self.assertIn("clip.wav", {item["name"] for item in files})

        status, payload, headers = self.request(
            "GET",
            "/inbox/file?name=clip.wav",
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, b"inbox-audio")
        self.assertEqual(headers.get("content-type"), "audio/wav")

        outside_secret = Path(self.temp.name) / "secret.wav"
        outside_secret.write_bytes(b"secret")
        status, payload, _ = self.request(
            "GET",
            "/inbox/file?name=" + quote("../secret.wav"),
        )
        self.assertEqual(status, 404)
        self.assertNotEqual(payload, b"secret")

    def test_path_validation_blocks_outside_projects_and_materials(self) -> None:
        outside = Path(self.temp.name) / "outside.dhf"
        outside.write_bytes(make_dhf())
        status, _, _ = self.request(
            "GET",
            "/dhf/file?path=" + quote(str(outside)),
        )
        self.assertEqual(status, 403)

        outside_material = Path(self.temp.name) / "outside.wav"
        outside_material.write_bytes(b"secret")
        status, _, _ = self.request(
            "GET",
            "/file?path=" + quote(str(outside_material)),
        )
        self.assertEqual(status, 403)

        status, _, _ = self.request("POST", "/project/delete?name=..")
        self.assertEqual(status, 400)
        status, _, _ = self.request("POST", "/save?project=..&kind=audio&name=x.wav", body=b"x")
        self.assertEqual(status, 400)

    def test_legacy_materials_are_not_migrated_on_startup(self) -> None:
        self.runtime.stop()
        legacy = self.projects / "Legacy" / "audio" / "old.wav"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_bytes(b"legacy")

        self.runtime = HostRuntime(self.config, TOKEN).start()
        self.port = self.runtime.port
        self.assertTrue(legacy.is_file())
        self.assertFalse((self.projects / "Legacy" / "old.wav").exists())

        status, payload, _ = self.request("GET", "/projects")
        self.assertEqual(status, 200)
        project = json.loads(payload)["projects"][0]
        self.assertIn(str(legacy), project["materials"]["audio"])

    def test_single_instance_lock_for_project_directory(self) -> None:
        second = HostRuntime(self.config, TOKEN)
        with self.assertRaises(AlreadyRunningError):
            second.start()

    def test_project_directory_lock_is_enforced_across_processes(self) -> None:
        script = (
            "import sys\n"
            "from pathlib import Path\n"
            "from hornet_host_core.locking import AlreadyRunningError, ProjectDirectoryLock\n"
            "try:\n"
            "    ProjectDirectoryLock(Path(sys.argv[1])).acquire()\n"
            "except AlreadyRunningError:\n"
            "    print('blocked')\n"
            "    raise SystemExit(0)\n"
            "print('acquired')\n"
            "raise SystemExit(1)\n"
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        result = subprocess.run(
            [sys.executable, "-c", script, str(self.config.projects_dir)],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("blocked", result.stdout)

    def test_optional_tool_endpoints_are_not_part_of_core(self) -> None:
        for method, path in (
            ("POST", "/open-tool?name=demucs"),
            ("POST", "/separate?name=input.wav"),
            ("POST", "/muscriptor/ensure?model=small"),
            ("GET", "/jobs"),
        ):
            status, _, _ = self.request(method, path)
            self.assertEqual(status, 404, f"{method} {path} should be absent")


if __name__ == "__main__":
    unittest.main()
