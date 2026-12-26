#!/usr/bin/env python3
"""Reproducible isolated read-only Service example for `downloads.fpack/1` (PLAN-002 T-02).

Starts a loopback mock conforming to `auto-get/docs/specs/downloads-service.md` §4
(`GET /api/health`, `POST /api/list` with `interface_version == "downloads.fpack/1"`
and policy-checked credential), executes positive + negative rejection cases, and
exits 0 only when all assertions pass. Zero real network or business writes.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
import urllib.error
import urllib.request

TEST_SYNTHETIC_TOKEN = "example-readonly-fixture"


class DownloadsReadonlyHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/api/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "interface": "downloads.fpack/1",
                    "capabilities": {"checksum_algorithms": ["crc32", "sha256"]},
                },
            )
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        if self.path == "/api/list":
            if body.get("interface_version") != "downloads.fpack/1":
                self._send_json(400, {"error": "unsupported_version"})
                return
            if body.get("cred") != TEST_SYNTHETIC_TOKEN:
                self._send_json(403, {"error": "permission_denied"})
                return
            self._send_json(
                200,
                {
                    "ok": True,
                    "scope": "owner",
                    "items": [
                        {
                            "task_id": "sample-task-01",
                            "state": "completed",
                            "bytes_written": 1048576,
                            "total_bytes": 1048576,
                        }
                    ],
                },
            )
            return
        self._send_json(404, {"error": "not_found"})


def _post(url: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def main() -> int:
    srv = HTTPServer(("127.0.0.1", 0), DownloadsReadonlyHandler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/health", timeout=3) as r:
            health = json.loads(r.read().decode("utf-8"))
        assert health["status"] == "ok" and health["interface"] == "downloads.fpack/1"

        # Positive read-only list call
        code, body = _post(
            f"{base}/api/list",
            {"interface_version": "downloads.fpack/1", "cred": TEST_SYNTHETIC_TOKEN, "scope": "owner"},
        )
        assert code == 200 and body["ok"] is True and len(body["items"]) == 1

        # Negative 1: unsupported interface version
        code_v, body_v = _post(
            f"{base}/api/list",
            {"interface_version": "downloads.fpack/99", "cred": TEST_SYNTHETIC_TOKEN},
        )
        assert code_v == 400 and body_v["error"] == "unsupported_version"

        # Negative 2: denied credential
        code_p, body_p = _post(
            f"{base}/api/list",
            {"interface_version": "downloads.fpack/1", "cred": "denied-principal"},
        )
        assert code_p == 403 and body_p["error"] == "permission_denied"

        print("DOWNLOADS_SERVICE_READONLY_EXAMPLE_OK")
        return 0
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
