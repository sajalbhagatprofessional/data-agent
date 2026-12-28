"""
The main file starts the local server for the data agent and
the server is designed to bind to localhost.
Only the standard libraries were used to prevent problems
using the start script.
"""

import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from agent import ask, report_csv
from llm_client import PROVIDERS, load_env
import os
from seed_data import build_database

ROOT = Path(__file__).parent
PORT = 8765


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            page = (ROOT / "static" / "index.html").read_bytes()
            self._send(page, "text/html; charset=utf-8")
        elif parsed.path.startswith("/static/"):
            file_path = ROOT / parsed.path.lstrip("/")
            if file_path.exists() and ROOT in file_path.resolve().parents:
                types = {".css": "text/css", ".js": "text/javascript"}
                self._send(file_path.read_bytes(),
                           types.get(file_path.suffix, "text/plain"))
            else:
                self._send(b"Not found", "text/plain", 404)
        elif parsed.path == "/api/report":
            name = parse_qs(parsed.query).get("name", [""])[0]
            try:
                csv_text = report_csv(name)
            except KeyError:
                self._send(b"Unknown report", "text/plain", 404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/csv")
            self.send_header("Content-Disposition",
                             f'attachment; filename="{name}.csv"')
            self.end_headers()
            self.wfile.write(csv_text.encode("utf-8"))
        elif parsed.path == "/api/health":
            self._send(b'{"status": "ok"}', "application/json")
        elif parsed.path == "/api/status":
            # be upfront if the freeform questions will work or not
            # it should not fail during the demo
            load_env()
            ready = [name for name, var, _url, _model in PROVIDERS
                     if os.environ.get(var)]
            body = json.dumps({"llm_providers_ready": ready}).encode()
            self._send(body, "application/json")
        else:
            self._send(b"Not found", "text/plain", 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/ask":
            self._send(b"Not found", "text/plain", 404)
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            result = ask(str(payload.get("question", "")).strip())
        except Exception as error:
            result = {"answer": f"Something went wrong: {error}",
                      "sql": None, "columns": [], "rows": []}
        self._send(json.dumps(result).encode("utf-8"), "application/json")

    def log_message(self, *args):
        pass  # lets keep the server quite


if __name__ == "__main__":
    build_database()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Riverbend Adventure Park reporting agent: {url}")
    print("Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
