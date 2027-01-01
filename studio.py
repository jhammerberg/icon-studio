"""Icon Studio. A loopback-only, single-user theme editor."""

import gzip
import json
import os
import secrets
import sys
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import palettes
from themes import ICONS, ROOT, STATE, Library, save

HOST = "127.0.0.1"
PORT = int(os.getenv("ICON_STUDIO_PORT", "8765"))
URL = f"http://{HOST}:{PORT}"
LIB = Library()
TOKEN = secrets.token_urlsafe(32)


def library():
    """Send only the representative SVGs, sharing repeated artwork between cards."""
    refs = {}
    assets = []

    def asset(svg):
        if svg not in refs:
            refs[svg] = len(assets)
            assets.append(svg.decode())
        return refs[svg]

    icons = {
        key: {
            "label": LIB.labels[key],
            "category": LIB.sections[key],
            "keys": aliases,
            "matches": LIB.matches.get(key, []),
            "shapes": LIB.shapes(key),
            "roles": {t: LIB.roles(key, t) for t in [*LIB.art, *LIB.extras.get(key, {})]},
            "choices": {
                theme: asset(LIB.artwork(key, theme))
                for theme in [*LIB.art, *LIB.extras.get(key, {})]
            },
        }
        for key, aliases in LIB.groups.items()
    }
    return gzip.compress(
        b"window.catalog="
        + json.dumps(
            {"icons": icons, "themes": LIB.families, "dock": LIB.dock, "assets": assets}
        ).encode()
        + b";"
    )


def mixes():
    data = []
    for file in sorted(STATE.glob("IconStudio-*.json")):
        if not (ICONS / file.stem).is_dir():
            continue
        try:
            data.append(LIB.validate(json.loads(file.read_text())["draft"]))
        except (KeyError, OSError, ValueError, TypeError):
            pass
    return data


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *args):
        pass

    def reply(self, data, typ="application/json", code=200, packed=False):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'",
        )
        if packed:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def valid(self):
        # Only this loopback origin may access the draft and installer.
        return self.headers.get("Host") == URL[7:] and self.headers.get("Origin", URL) == URL

    def do_GET(self):
        if not self.valid():
            return self.reply({}, code=403)
        files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/ui.js": ("ui.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
            "/studio.svg": ("studio.svg", "image/svg+xml"),
        }
        if self.path in files:
            f, kind = files[self.path]
            return self.reply((ROOT / f).read_bytes(), kind)
        if self.path == "/library":
            return self.reply(self.server.catalog, "text/javascript", packed=True)
        if self.path == "/palettes":
            return self.reply(palettes.suggestions())
        if self.path == "/session.js":
            return self.reply(
                b"window.initial="
                + json.dumps(
                    {
                        "token": TOKEN,
                        "draft": LIB.draft(),
                        "mixes": mixes(),
                        "palettes": palettes.suggestions(),
                    }
                ).encode()
                + b";",
                "text/javascript",
            )
        if self.path == "/session":
            return self.reply(
                {
                    "token": TOKEN,
                    "draft": LIB.draft(),
                    "mixes": mixes(),
                    "palettes": palettes.suggestions(),
                }
            )
        if self.path == "/health":
            self.server.last = time.monotonic()
            return self.reply({"app": "Icon Studio"})
        self.reply({}, code=404)

    def do_POST(self):
        if (
            not self.valid()
            or self.headers.get("Origin") != URL
            or self.headers.get("X-Studio") != TOKEN
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply({}, code=403)
        if self.path not in ("/draft", "/install"):
            return self.reply({}, code=404)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n < 32768:
                raise ValueError("Invalid request size.")
            draft = LIB.validate(json.loads(self.rfile.read(n)))
            if len(draft["name"]) > 40:
                raise ValueError("Use up to 40 characters.")
            self.server.last = time.monotonic()
            save(STATE / "draft.json", draft)
            if self.path == "/install":
                path = LIB.install(draft)
                return self.reply({"path": str(path), "mixes": mixes()})
            self.reply({"ok": True})
        except (ValueError, KeyError, OSError, TypeError) as e:
            self.reply({"error": str(e)}, code=400)


def main():
    launch = "--no-browser" not in sys.argv
    try:
        server = HTTPServer((HOST, PORT), Handler)
    except OSError:
        if launch:
            with urllib.request.urlopen(URL + "/health", timeout=2) as response:
                if json.load(response) == {"app": "Icon Studio"}:
                    webbrowser.open(URL)
                    return
        raise
    server.catalog = library()
    server.timeout = 10
    server.last = time.monotonic()
    print(URL, flush=True)
    if launch:
        webbrowser.open(URL)
    with server:
        while time.monotonic() - server.last < 1800:
            server.handle_request()


if __name__ == "__main__":
    main()
