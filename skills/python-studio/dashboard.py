"""Zero-dependency local HTTP server for the Python Studio Live Dashboard UI.

Usage:
  python3 dashboard.py --project /path/to/song-dir [--port 8765]

Serves:
  GET /                -> dashboard.html
  GET /api/state       -> <project>/.studio/session.json (live-polled by the UI)
  GET /audio/<relpath> -> Range-enabled audio streaming for master renders & solo stems
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

SKILL_DIR = Path(__file__).resolve().parent
DASHBOARD_HTML = SKILL_DIR / "dashboard.html"


def make_handler(project_dir: Path):
    project_root = project_dir.resolve()
    state_file = project_root / ".studio" / "session.json"

    class StudioHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:
            # Keep terminal clean unless debugging
            pass

        def _send_bytes(self, body: bytes, content_type: str, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _serve_audio_file(self, file_path: Path) -> None:
            try:
                resolved = file_path.resolve()
                resolved.relative_to(project_root)
            except Exception:
                self._send_bytes(b"Forbidden", "text/plain", status=HTTPStatus.FORBIDDEN)
                return

            if not resolved.is_file():
                self._send_bytes(b"Not found", "text/plain", status=HTTPStatus.NOT_FOUND)
                return

            size = resolved.stat().st_size
            ctype, _ = mimetypes.guess_type(str(resolved))
            ctype = ctype or "application/octet-stream"
            range_hdr = self.headers.get("Range")

            start, end = 0, size - 1
            status = HTTPStatus.OK
            if range_hdr:
                m = re.match(r"bytes=(\d*)-(\d*)", range_hdr.strip())
                if m:
                    if m.group(1):
                        start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                    if start > end or start >= size:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    status = HTTPStatus.PARTIAL_CONTENT

            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()

            with open(resolved, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except BrokenPipeError:
                        break
                    remaining -= len(chunk)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                html = DASHBOARD_HTML.read_bytes()
                self._send_bytes(html, "text/html; charset=utf-8")
                return

            if path == "/api/state":
                if state_file.exists():
                    try:
                        data = state_file.read_bytes()
                        self._send_bytes(data, "application/json; charset=utf-8")
                        return
                    except Exception:
                        pass
                fallback = json.dumps({
                    "title": project_root.name,
                    "subtitle": "Waiting for Python Studio session...",
                    "project_dir": str(project_root),
                    "bpm": 120.0,
                    "time_sig": "4/4",
                    "key": "",
                    "total_beats": 0,
                    "duration_sec": 0,
                    "status": "idle",
                    "status_detail": f"Watching {state_file}",
                    "sections": [],
                    "tracks": [],
                    "renders": [],
                    "active_render": None,
                    "log": [{"time": "--:--:--", "level": "info", "message": "Dashboard ready. Run your Python Studio script to stream live progress."}],
                }).encode("utf-8")
                self._send_bytes(fallback, "application/json; charset=utf-8")
                return

            if path.startswith("/audio/"):
                rel = unquote(path[len("/audio/"):]).lstrip("/")
                self._serve_audio_file(project_root / rel)
                return

            self._send_bytes(b"Not found", "text/plain", status=HTTPStatus.NOT_FOUND)

    return StudioHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Python Studio Live Dashboard Server")
    parser.add_argument("--project", required=True, help="Project directory containing .studio/session.json")
    parser.add_argument("--port", type=int, default=8765, help="Local port (default: 8765)")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    args = parser.parse_args()

    project_dir = Path(args.project).expanduser().resolve()
    project_dir.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(project_dir))
    print(f"Python Studio Dashboard running at http://{args.host}:{args.port} (project: {project_dir})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
