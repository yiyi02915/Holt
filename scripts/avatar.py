"""Serve only the 48 user-supplied portrait frames on the browser machine."""
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    names = [f"v{i}.jpg" for i in range(9)] + [f"l{i}.jpg" for i in range(39)]
    frames = {"/" + name: (args.directory / name).read_bytes() for name in names}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            origin = self.headers.get("Origin")
            if origin not in {"http://localhost:18769", "http://127.0.0.1:18769"}:
                self.send_error(403)
                return
            if self.path not in frames:
                self.send_error(404)
                return
            data = frames[self.path]
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    print("Loaded 48 frames on http://127.0.0.1:18773", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", 18773), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
