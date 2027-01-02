"""Private, opt-in desktop listener. Share the API engine, never its admin routes."""
import os
import re
import threading
from urllib.parse import urlsplit

from . import server

READ = re.compile(
    r"/(?:app|details|settings|libraries|i18n)\.js|/vendor/(?:alpine\.min\.js|tailadmin\.css)"
    r"|/favicon(?:-16|-32)?\.(?:png|svg)|/apple-touch-icon\.png"
    r"|/api/(?:workspaces|timeline(?:/[0-9]+/[0-9]+)?|persons(?:/named|/[0-9]+(?:/memories)?)?"
    r"|faces/(?:status|thumb/[0-9]+\.jpg)|media/(?:status|albums?|[0-9]+/(?:view|video|thumb\.jpg|details))"
    r"|vision/(?:status|tags|frame/(?:%40|@)media/[0-9]+/[0-9]+(?:\.[0-9]+)?\.jpg)"
    r"|memories(?:/[0-9]+/(?:file|poster))?)"
)
FILM = re.compile(r"/api/(?:persons/[0-9]+/memories|memories/search)(?:/preview)?")
PERSON = re.compile(r"/api/persons/[0-9]+")
DATE = re.compile(r"/api/media/[0-9]+/date")


class DesktopHandler(server.Handler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", "frame-ancestors tauri://localhost http://tauri.localhost "
                         "https://tauri.localhost; connect-src 'self'; object-src 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def trusted(self):
        return self.headers.get_all("Host") == [self.server.desktop_host]

    def deny(self):
        self.json({"error": "This action is unavailable in the desktop client."}, 403)

    do_DELETE = do_HEAD = deny

    def do_GET(self):
        if not self.trusted():
            return self.deny()
        path = urlsplit(self.path).path
        if path == "/desktop/connect":
            return self.static("/desktop-connect.html")
        if path == "/":
            return self.static("/")
        if path == "/desktop.js":
            return self.static(path)
        if path == "/desktop/status":
            return self.json({"type": "memorylens-library", "protocol": 1,
                              "library": self.server.library})
        if path == "/api/ui.js":
            data = b"window.archiveOnly=true;window.desktopClient=true;"
            if getattr(self.server, "personal", False):
                data += b"window.personalLibrary=true;"
            if self.server.allow_dates:
                data += b"window.desktopDates=true;"
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if path == "/api/faces/suggestions":
            return self.json([])
        if path == "/api/music":
            return self.json({"moods": [], "tracks": []})
        if not READ.fullmatch(path):
            return self.deny()
        return super().do_GET()

    def body(self):
        return self.payload

    def do_POST(self):
        path = urlsplit(self.path).path
        if (not self.trusted() or self.headers.get_all("Origin") != ["http://" + self.server.desktop_host]
                or self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1):
            return self.deny()
        naming = getattr(self.server, "personal", False) and PERSON.fullmatch(path)
        if not (naming or path == "/api/vision/search" or FILM.fullmatch(path) or
                (self.server.allow_dates and DATE.fullmatch(path))):
            return self.deny()
        try:
            if not 0 < int(self.headers["Content-Length"]) <= 65536:
                return self.deny()
            self.payload = super().body()
        except (ValueError, RecursionError):
            return self.deny()
        if not isinstance(self.payload, dict):
            return self.deny()
        if naming and (set(self.payload) != {"name", "membership"}
                       or not isinstance(self.payload["name"], str)
                       or not isinstance(self.payload["membership"], str)
                       or not self.payload["membership"]):
            return self.deny()
        if DATE.fullmatch(path) and (self.payload.get("whole") or "date" not in self.payload):
            return self.deny()
        if FILM.fullmatch(path) and self.payload.get("music"):
            return self.deny()
        return super().do_POST()


def start(config):
    port = int(os.getenv("MEMORYLENS_DESKTOP_PORT", "0"))
    if not port:
        return
    library = os.environ["MEMORYLENS_DESKTOP_ID"]
    if not re.fullmatch("[a-f0-9]{32}", library) or not 1024 <= port <= 65535:
        raise ValueError("Invalid desktop configuration")
    from . import modes
    listener = server.ArchiveServer((config.bind, port), modes.LibraryHandler)
    modes.configure(listener, library, f"127.0.0.1:{port}",
                    editing=os.getenv("MEMORYLENS_DESKTOP_EDITOR") == "1")
    threading.Thread(target=listener.serve_forever, daemon=True, name="desktop").start()
