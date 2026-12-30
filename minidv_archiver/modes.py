"""Opt-in trusted-household listener. Mode choice is not user authentication."""
import secrets
from urllib.parse import urlsplit
import re

from . import desktop, server

EDIT = re.compile(
    r"/api/(?:media/(?:[0-9]+/(?:date|details)|album/date)"
    r"|persons/(?:delete|dissolve|[0-9]+(?:/merge|/reject|/approve-all)?)"
    r"|faces/tracks/[0-9]+/move)"
)
DOWNLOAD = re.compile(r"/api/media/[0-9]+/original")
DELETE_FILM = re.compile(r"/api/memories/[0-9]+")


def configure(listener, library, host, *, editing=False):
    listener.library = library
    listener.desktop_host = host
    listener.allow_dates = False
    listener.personal = False
    listener.edit_key = secrets.token_urlsafe(32) if editing else None


class LibraryHandler(desktop.DesktopHandler):
    """Viewer is the baseline. No cookie, global mode or persistent browser grant."""

    def editor(self):
        key = self.server.edit_key
        return bool(key and self.headers.get_all("X-MemoryLens-Editor") == [key])

    def same_origin(self):
        return self.trusted() and self.headers.get_all("Origin") == ["http://" + self.server.desktop_host]

    def do_GET(self):
        if not self.trusted():
            return self.deny()
        path = urlsplit(self.path).path
        if path == "/":
            return self.static("/choose.html")
        if path in ("/viewer", "/editor"):
            if path == "/editor" and not self.server.edit_key:
                return self.deny()
            return self.static("/")
        if path == "/api/ui.js":
            return self.static("/mode.js")
        if path == "/desktop/status":
            return self.json({"type": "memorylens-library", "protocol": 1,
                              "library": self.server.library, "modes": True,
                              "editing": bool(self.server.edit_key)})
        if DOWNLOAD.fullmatch(path) or (path == "/api/faces/suggestions" and self.editor()):
            return server.Handler.do_GET(self)
        return super().do_GET()

    def do_POST(self):
        path = urlsplit(self.path).path
        if not self.same_origin():
            return self.deny()
        if path != "/desktop/mode" and not EDIT.fullmatch(path):
            # Existing restricted desktop routes cover search and silent films.
            return super().do_POST()
        if (self.headers.get_content_type() != "application/json"
                or self.headers.get_all("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1):
            return self.deny()
        try:
            if not 0 < int(self.headers["Content-Length"]) <= 65536:
                return self.deny()
            self.payload = server.Handler.body(self)
        except (ValueError, RecursionError):
            return self.deny()
        if not isinstance(self.payload, dict):
            return self.deny()
        if path == "/desktop/mode":
            if self.payload == {"mode": "viewer"}:
                return self.json({"mode": "viewer"})
            if self.payload == {"mode": "editor"} and self.server.edit_key:
                return self.json({"mode": "editor", "key": self.server.edit_key})
            return self.deny()
        if not self.editor():
            return self.deny()
        if desktop.PERSON.fullmatch(path) and "name" in self.payload and not self.payload.get("membership"):
            return self.deny()
        return server.Handler.do_POST(self)

    def do_DELETE(self):
        if (not self.same_origin() or not self.editor()
                or not DELETE_FILM.fullmatch(urlsplit(self.path).path)):
            return self.deny()
        return server.Handler.do_DELETE(self)

    def end_headers(self):
        if urlsplit(self.path).path.startswith(("/desktop/", "/api/")):
            self.send_header("Cache-Control", "private, no-store")
        super().end_headers()
