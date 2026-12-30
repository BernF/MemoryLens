"""Exercise component selection, reuse and rejection without network access."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from components import Components, WHEELS

assert set(WHEELS) == {"arm64", "amd64"}
for arch, packages in WHEELS.items():
    for key, (url, digest, size) in packages.items():
        assert url.startswith("https://files.pythonhosted.org/packages/")
        assert url.endswith(f"cp313-cp313-win_{arch}.whl")
        assert len(bytes.fromhex(digest)) == 32 and size > 0

with tempfile.TemporaryDirectory() as tmp, patch("components.urllib.request.build_opener") as client:
    root = Path(tmp).resolve()
    data = BytesIO()
    with ZipFile(data, "w") as wheel:
        wheel.writestr("example/empty.txt", b"fixture")
    payload = data.getvalue()
    digest = sha256(payload).hexdigest()
    spec = ("https://files.pythonhosted.org/packages/example", digest, len(payload))
    specs = {"numpy": spec, "ctranslate2": WHEELS["arm64"]["ctranslate2"]}
    cache = Components(root, specs)
    cache.restore()
    assert len(cache.missing("speech")) == 2
    client.assert_not_called()
    request = client.return_value.open
    stop = threading.Event()
    request.return_value = BytesIO(b"x" * len(payload))
    try:
        cache.setup("faces", lambda n: None, stop)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a corrupt download")
    assert not list(root.glob("*.whl"))
    request.return_value = BytesIO(payload)
    progress = []
    cache.setup("faces", progress.append, stop)
    assert progress[-1] == len(payload)
    assert not cache.missing("visual") and len(cache.missing("speech")) == 1
    cache.setup("visual", progress.append, stop)
    assert request.call_count == 2
    cached = next(root.glob("*.whl"))
    cached.write_bytes(b"bad")
    cache.recheck()
    assert cache.missing("faces")
    new = Components(root, specs)
    new.restore()
    assert new.missing("visual") and request.call_count == 2
