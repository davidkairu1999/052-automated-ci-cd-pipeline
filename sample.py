"""Small dependency-free, versioned loopback HTTP application."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def response(path, metadata):
    parsed = urlsplit(path)
    if parsed.path == "/health":
        return 200, {"status": "ok", **metadata}
    if parsed.path == "/version":
        return 200, metadata
    if parsed.path == "/hello":
        query = parse_qs(parsed.query, keep_blank_values=True)
        if set(query) - {"name"} or len(query.get("name", ["World"])) != 1:
            return 422, {"error": "supply one name"}
        name = query.get("name", ["World"])[0]
        if (
            not name.isascii()
            or not 1 <= len(name) <= 40
            or not all(char.isalnum() or char in " -" for char in name)
        ):
            return 422, {"error": "name must contain 1–40 ASCII letters, digits, spaces or hyphens"}
        return 200, {"message": f"Hello, {name}!", "version": metadata["version"]}
    return 404, {"error": "not found"}


def main(metadata):
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18052)
    args = parser.parse_args()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = response(self.path, metadata)
            encoded = json.dumps(body, sort_keys=True).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, _format, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(json.dumps({"host": "127.0.0.1", "port": server.server_port}), flush=True)
        server.serve_forever(poll_interval=0.1)
