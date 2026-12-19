"""
Lightweight local dev server that mirrors Vite's `public/` asset routing
so the project can be run and tested locally even without Node.js installed.
Usage: python scripts/dev_server.py [port]
"""
import http.server
import socketserver
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5173


class ViteMirrorHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
    }

    def translate_path(self, path):
        clean = unquote(path.split("?", 1)[0].split("#", 1)[0]).lstrip("/")
        if not clean:
            return str(ROOT / "index.html")
        # Check root first, then public/ (just like Vite)
        root_candidate = ROOT / clean
        if root_candidate.exists():
            return str(root_candidate)
        pub_candidate = PUBLIC / clean
        if pub_candidate.exists():
            return str(pub_candidate)
        return str(root_candidate)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with ThreadedTCPServer(("", PORT), ViteMirrorHandler) as httpd:
        print(f"Tang Poetry Karuta Web dev server running at http://localhost:{PORT}")
        httpd.serve_forever()
