"""What every page served to this computer needs: replies, and refusing other websites."""

import json
import re
from http.server import BaseHTTPRequestHandler
from pathlib import Path

MAX_BODY = 64 * 1024 * 1024
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def byte_range(header: str | None, size: int) -> tuple[int, int] | None:
    """First and last byte asked for. None means the whole file; ValueError means it can't be served."""
    match = _RANGE.fullmatch(header or "")
    if not match or match.group(1) == match.group(2) == "":
        return None
    first, last = match.groups()
    if first == "":  # the last n bytes
        start, end = max(0, size - int(last)), size - 1
    else:
        start, end = int(first), min(int(last or size - 1), size - 1)
    if start > end:
        raise ValueError("range outside the file")
    return start, end


class LocalHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def handle(self) -> None:
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True  # the browser moved on, such as to another clip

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

    def send_clip(self, clip: Path) -> None:
        """Browsers ask for videos in parts, and Safari plays nothing without them."""
        size = clip.stat().st_size
        try:
            part = byte_range(self.headers.get("Range"), size)
        except ValueError:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        start, end = part or (0, size - 1)
        self.send_response(206 if part else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store")
        if part:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(clip, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left and (data := f.read(min(left, 1 << 20))):
                self.wfile.write(data)
                left -= len(data)
