"""One temporary, explicitly selected trusted IPv4 network per desktop host."""
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
import os
import socket
import threading

import psutil

from minidv_archiver import modes, server

PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
PORT = 8093


def interfaces():
    active = psutil.net_if_stats()
    result = {}
    for name, addresses in psutil.net_if_addrs().items():
        if name not in active or not active[name].isup:
            continue
        for addr in addresses:
            if addr.family != socket.AF_INET or not addr.netmask:
                continue
            try:
                local = IPv4Interface((addr.address, addr.netmask))
            except ValueError:
                continue
            if local.network.prefixlen >= 31 or not any(local.network.subnet_of(net) for net in PRIVATE):
                continue
            if local.ip in (local.network.network_address, local.network.broadcast_address):
                continue
            result[f"{name} · {local}"] = local
    return result


class NetworkServer(server.ArchiveServer):
    # POSIX needs SO_REUSEADDR to restart while old connections are in TIME_WAIT.
    # On Windows it can permit a second bind to a live listener.
    allow_reuse_address = os.name == "posix"
    allow_reuse_port = False

    def __init__(self, *args):
        self.clients = set()
        self.guard = threading.Lock()
        self.closed = threading.Event()
        super().__init__(*args)

    def verify_request(self, request, client_address):
        with self.guard:
            if self.closed.is_set() or IPv4Address(client_address[0]) not in self.network:
                return False
            self.clients.add(request)
            return True

    def close_request(self, request):
        with self.guard:
            self.clients.discard(request)
        super().close_request(request)

    def disconnect(self):
        self.closed.set()
        self.edit_key = None
        with self.guard:
            for client in self.clients:
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        self.shutdown()
        self.server_close()

    def get_request(self):
        sock, peer = super().get_request()
        sock.settimeout(30)
        return sock, peer


class Sharing:
    def __init__(self, library):
        self.library = library
        self.listener = None
        self.lock = threading.Lock()

    def stop(self):
        with self.lock:
            self._stop()

    def _stop(self):
        http = self.listener
        if http:
            http.disconnect()
            self.listener = None

    def _watch(self, http):
        while not http.closed.wait(3):
            try:
                if http.selected in interfaces():
                    continue
            except Exception:
                pass
            with self.lock:
                if http is self.listener:
                    self._stop()
            break

    def request(self, action, selected=None):
        with self.lock:
            if action == "stopSharing":
                self._stop()
                return {"active": False}
            choices = interfaces()
            if action in ("shareViewer", "shareEditor"):
                if self.listener or selected not in choices:
                    raise ValueError("Stop sharing or select an available private network.")
                interface = choices[selected]
                try:
                    http = NetworkServer((str(interface.ip), PORT), modes.LibraryHandler)
                except OSError as exc:
                    raise ValueError("Cannot open this network address. Check the connection and port 8093.") from exc
                http.selected = selected
                http.network = interface.network
                modes.configure(http, self.library, f"{interface.ip}:{PORT}", editing=action == "shareEditor")
                self.listener = http
                threading.Thread(target=http.serve_forever, args=(0.1,), daemon=True).start()
                threading.Thread(target=self._watch, args=(http,), daemon=True).start()
            elif action != "networks":
                raise ValueError("Unknown sharing action.")
            http = self.listener
            if not http:
                return {"active": False, "networks": list(choices)}
            return {"active": True, "network": str(http.network),
                    "address": "http://" + http.desktop_host, "editing": bool(http.edit_key)}
