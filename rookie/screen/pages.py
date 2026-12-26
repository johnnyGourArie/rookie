"""The files the page is made of, and the recorded first day: python3 -m rookie tour.

None of this needs a model, a key or a package. The recorded day only sends
files, so it can also be saved as a folder and put on any web server.
"""
from __future__ import annotations

import contextlib
import html
import os
import shutil
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import config, console

HERE = Path(__file__).parent
FIRST_DAY = config.ROOT / "recordings" / "first-day"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2",
         ".json": "application/json", ".mp3": "audio/mpeg"}


def page_files() -> dict[str, tuple[Path, str]]:
    """{address: (file, type)}, listed once at the start. No other file can be reached, whatever is asked."""
    found = {place + path.relative_to(folder).as_posix(): (path, TYPES[path.suffix])
             for place, folder in (("/", HERE), ("/day/", FIRST_DAY))
             for path in folder.rglob("*") if path.suffix in TYPES}
    return {**found, "/": found["/index.html"]}


def tour_page(live: bool = False, address: str = "") -> bytes:
    """The same page, set to play the recorded day. `live` means that a real Rookie is one link away."""
    page = (HERE / "index.html").read_text(encoding="utf-8")
    page = page.replace('data-mode="live"', 'data-mode="tour"' + (' data-live="yes"' if live else ""), 1)
    if address:                               # what a chat shows when someone sends the link
        where = html.escape(address.rstrip("/") + "/", quote=True)
        about = "Watch it read the handbook, take a call, get one wrong, and repair its own rules."
        page = page.replace("</title>\n", f"""</title>
<meta property="og:title" content="Rookie, an AI phone agent on its first day">
<meta property="og:description" content="{about}">
<meta property="og:type" content="website">
<meta property="og:url" content="{where}">
<meta property="og:image" content="{where}social.png">
<meta name="twitter:card" content="summary_large_image">
""", 1)
    return page.encode()


class Tour(BaseHTTPRequestHandler):
    files: dict

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        file, kind = self.files.get(path, (None, "text/plain; charset=utf-8"))
        body = tour_page() if path in ("/", "/index.html") else file.read_bytes() if file else b"Not found."
        self.send_response(200 if file else 404)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    """Answers this computer only. Several pages at once are fine."""

    daemon_threads = True
    request_queue_size = 64
    allow_reuse_address = os.name == "posix"    # on Windows it would let two programs have the same port

    def __init__(self, port: int, handler: type):
        try:
            super().__init__(("127.0.0.1", port), handler)
        except OSError as error:
            raise config.Trouble(f"Port {port} is not free: {error.strerror}. Maybe Rookie runs in another window "
                                 "already. Close that one, or add another port:  --port 8400") from error


def make_tour(port: int) -> Server:
    return Server(port, type("Tour", (Tour,), {"files": page_files()}))


def stay(what: str, server: Server, open_browser: bool) -> None:
    """Says where the page is, opens it, and serves it until Ctrl+C."""
    url = f"http://127.0.0.1:{server.server_port}"
    console.title(what, "It stops when you press Ctrl+C.")
    console.out(f"\n    {console.bold(url)}\n")
    if open_browser:
        threading.Timer(0.3, webbrowser.open, [url]).start()
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()


def play(port: int, open_browser: bool = True) -> None:
    stay("Rookie's first day is ready to watch", make_tour(port), open_browser)


def save(folder: Path, address: str = "") -> int:
    """The recorded day as a folder of files, for a web server. Returns how many there are."""
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise config.Trouble(f"{folder} is {'not empty' if folder.is_dir() else 'a file'}. Name a new folder.")
    files = {path: file for path, (file, _) in page_files().items() if path != "/"}
    files["/social.png"] = config.ROOT / "docs" / "pictures" / "social.png"
    for path, file in files.items():
        if file.exists():
            target = folder / path[1:]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
    (folder / "index.html").write_bytes(tour_page(address=address))
    return sum(1 for path in folder.rglob("*") if path.is_file())
