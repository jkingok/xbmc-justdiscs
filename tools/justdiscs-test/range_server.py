#!/usr/bin/env python3
"""Static HTTP server with byte-range support and a JSON-lines request log.

Python's http.server ignores Range headers, but Kodi seeks inside ISOs with
them, so this subclass answers 206 Partial Content and records every request.

Usage: range_server.py DIR [--port 8000] [--log requests.jsonl]
"""
import argparse
import json
import os
import re
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


class RangeHandler(SimpleHTTPRequestHandler):
    log_path = None
    _log_lock = threading.Lock()

    def _record(self, status, start=None, end=None, sent=0):
        if not self.log_path:
            return
        entry = {"t": round(time.time(), 3), "method": self.command, "path": self.path,
                 "range": self.headers.get("Range"), "status": status,
                 "start": start, "end": end, "bytes": sent}
        with self._log_lock, open(self.log_path, "a") as f:
            f.write(json.dumps(entry) + "\n")

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def do_HEAD(self):
        super().do_HEAD()
        self._record(200)

    def do_GET(self):
        path = self.translate_path(self.path)
        header = self.headers.get("Range")
        if not header or not os.path.isfile(path):
            super().do_GET()
            self._record(200 if os.path.exists(path) else 404)
            return
        size = os.path.getsize(path)
        m = RANGE_RE.match(header.strip())
        if not m or m.groups() == ("", ""):
            self.send_error(416)
            self._record(416)
            return
        first, last = m.groups()
        if first == "":
            start, end = max(0, size - int(last)), size - 1
        else:
            start = int(first)
            end = min(int(last), size - 1) if last else size - 1
        if start >= size or start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            self._record(416, start)
            return
        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        sent = 0
        try:
            with open(path, "rb") as f:
                f.seek(start)
                while sent < length:
                    chunk = f.read(min(1 << 16, length - sent))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    sent += len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        self._record(206, start, end, sent)


def make_server(directory, port, log_path, host="0.0.0.0"):
    handler = partial(type("H", (RangeHandler,), {"log_path": log_path}), directory=directory)
    return ThreadingHTTPServer((host, port), handler)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--log")
    a = ap.parse_args()
    srv = make_server(a.directory, a.port, a.log)
    print(f"Serving {a.directory} on port {a.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
