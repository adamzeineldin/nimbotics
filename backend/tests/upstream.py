"""A local stand-in for raw.githubusercontent.com, so download tests use real HTTP without the internet."""

from __future__ import annotations

import gzip
import threading
from collections.abc import Iterator, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from app.menagerie_pin import MENAGERIE_COMMIT

KILL_WAIT_S = 30
HUGE_EXTRA_BYTES = 8 * 1024 * 1024
SERVER_POLL_S = 0.02  # shutdown() waits up to one poll


class CheckoutFiles(Mapping[str, bytes]):
    """Serves the real Menagerie checkout read-only, one file at a time, without loading 237 MB up front."""

    def __init__(self, checkout: Path) -> None:
        self.checkout = checkout

    def __getitem__(self, path: str) -> bytes:
        if path not in self:
            raise KeyError(path)
        return (self.checkout / path).read_bytes()

    def __contains__(self, path: object) -> bool:
        return isinstance(path, str) and ".." not in path.split("/") and (self.checkout / path).is_file()

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0


class Upstream:
    """A local stand-in for raw.githubusercontent.com with scripted faults per file (popped in request order)."""

    def __init__(self, tree: Mapping[str, bytes]) -> None:
        self.tree = tree
        self.script: dict[str, list[str]] = {}
        self.requests: list[str] = []
        self.stalling = threading.Event()
        self.release = threading.Event()
        lock = threading.Lock()
        upstream = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                prefix = f"/{MENAGERIE_COMMIT}/"
                path = unquote(self.path).removeprefix(prefix)
                with lock:
                    upstream.requests.append(path)
                    fault = upstream.script[path].pop(0) if upstream.script.get(path) else "ok"
                if path not in upstream.tree or fault == "404":
                    return self._send(404, b"not found")
                body = upstream.tree[path]
                if fault in ("429", "500", "503"):
                    return self._send(int(fault), b"later")
                if fault == "wrong":
                    return self._send(200, b"Z" + body[1:] if body else b"Z")
                if fault == "short_declared":
                    return self._send(200, body[:-1])
                if fault == "long":
                    return self._send(200, body + b"extra")
                if fault == "huge":
                    return self._send(200, body + b"x" * HUGE_EXTRA_BYTES)
                if fault == "gzip":
                    return self._send(200, gzip.compress(body), {"Content-Encoding": "gzip"})
                if fault == "cut":  # promises every byte, then the connection drops
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body[: len(body) // 2])
                    self.wfile.flush()
                    self.close_connection = True
                    return None
                if fault == "stall":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body[: len(body) // 2])
                    self.wfile.flush()
                    upstream.stalling.set()
                    upstream.release.wait(KILL_WAIT_S)
                    self.close_connection = True
                    return None
                return self._send(200, body)

            def _send(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
                self.send_response(status)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, args=(SERVER_POLL_S,), daemon=True).start()

    def close(self) -> None:
        self.release.set()
        self.server.shutdown()
        self.server.server_close()

    def hits(self, path: str) -> int:
        return self.requests.count(path)
