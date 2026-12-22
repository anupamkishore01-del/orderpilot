"""Local demo server. Binds only to loopback and never accepts file paths."""

import argparse
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import orderpilot
import storage

agent = orderpilot.build_agent(queue=storage.LOCAL / "demo.sqlite")


def execute(value):
    return orderpilot.ask(agent, value)


class Demo(BaseHTTPRequestHandler):
    def send(self, status, body, mime="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path != "/":
            return self.send(404, {})
        self.send(200, Path(__file__).with_name("index.html").read_bytes(), "text/html")

    def do_POST(self):
        host = "127.0.0.1:" + str(self.server.server_port)
        if (
            self.headers.get("Host") != host
            or self.headers.get("Origin") not in (None, "http://" + host)
            or self.path != "/run"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send(403, {})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 8192:
                raise ValueError
            value = json.loads(self.rfile.read(size))["input"]
            if not isinstance(value, str):
                raise ValueError
            result = execute(value)
        except (ValueError, KeyError, TypeError):
            return self.send(400, {"error": "Check the input and try again."})
        except Exception:
            return self.send(
                500, {"error": "The local run failed. Check the demo setup."}
            )
        self.send(200, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--open", action="store_true", help="Open the local demo in a browser"
    )
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Demo)
    except OSError as error:
        import errno

        if (
            not args.open
            or error.errno != errno.EADDRINUSE
            and getattr(error, "winerror", 0) != 10048
        ):
            raise
        server = ThreadingHTTPServer(("127.0.0.1", 0), Demo)
    with server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        if args.open:
            webbrowser.open(f"http://127.0.0.1:{server.server_port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
