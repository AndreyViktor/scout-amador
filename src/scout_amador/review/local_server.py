"""What every page served to this computer needs: replies, and refusing other websites."""

import json
from http.server import BaseHTTPRequestHandler

MAX_BODY = 64 * 1024 * 1024


class LocalHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def end_headers(self) -> None:
        """Stop other websites from embedding a reply: a request for a video or image names no origin."""
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def reply(self, code: int, body: bytes, kind: str, cache: str = "no-store") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, code: int, data: object) -> None:
        self.reply(code, json.dumps(data).encode(), "application/json")

    def read_json(self) -> object:
        size = int(self.headers.get("Content-Length", 0))
        if size > MAX_BODY:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(size))

    def local(self) -> bool:
        """Refuse other websites open in the same browser, including through DNS tricks."""
        host = f"127.0.0.1:{self.server.server_address[1]}"
        return self.headers.get("Host") == host and self.headers.get("Origin") in (None, f"http://{host}")
