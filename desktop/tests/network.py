"""Use mock adapter records and bind the real service only to loopback."""
from ipaddress import IPv4Interface
import errno
import http.client
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root.parent), str(root / "service")]
import lan

records = [SimpleNamespace(family=socket.AF_INET, address=ip, netmask=mask)
           for ip, mask in [('192.168.5.12', '255.255.255.0'), ('10.0.1.2', '255.0.0.0'),
                            ('172.17.1.8', '255.240.0.0'), ('127.0.0.1', '255.0.0.0'),
                            ('192.168.1.4', '255.0.0.0'), ('8.8.8.8', '255.255.255.0')]]
with patch.object(lan.psutil, 'net_if_addrs', return_value={'fixture': records}), \
     patch.object(lan.psutil, 'net_if_stats', return_value={'fixture': SimpleNamespace(isup=True)}):
    assert len(lan.interfaces()) == 3

sharing = lan.Sharing("c" * 32)
assert sharing.listener is None
with patch.object(lan, "interfaces", return_value={"local": IPv4Interface("127.0.0.1/32")}), \
     patch.object(lan, "PORT", 0):
    try:
        sharing.request("shareEditor", "invalid")
        raise AssertionError("Accepted an unlisted interface")
    except ValueError:
        pass
    for enabled in (False, True, False):
        info = sharing.request("shareEditor" if enabled else "shareViewer", "local")
        try:
            listener = sharing.listener
            # Pick a free port once, then exercise the same address on every restart.
            lan.PORT = listener.server_address[1]
            assert info["editing"] is enabled
            try:
                duplicate = lan.NetworkServer(listener.server_address, lan.modes.LibraryHandler)
            except OSError as exc:
                assert exc.errno in (errno.EADDRINUSE, errno.EACCES)
            else:
                duplicate.server_close()
                raise AssertionError("Two listeners bound the same live address")
            assert not listener.verify_request(None, ("192.168.5.18", 12345))
            conn = http.client.HTTPConnection(*listener.server_address, timeout=4)
            conn.request("POST", "/desktop/mode", json.dumps({"mode": "editor"}),
                         {"Content-Type": "application/json", "Host": listener.desktop_host,
                          "Origin": info["address"]})
            # Wait for the server to initiate close so its port can enter TIME_WAIT.
            with conn.sock.makefile("rb") as stream:
                response = conn.getresponse()
                assert response.status == (200 if enabled else 403)
                response.read()
                assert stream.read(1) == b""
            conn.close()
        finally:
            sharing.stop()
        assert sharing.listener is None and listener.closed.is_set()
print("Network selection, subnet boundaries, Viewer default, editing opt-in, exclusive binding and immediate restart OK")
