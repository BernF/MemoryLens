"""Installation-wide preferences. Docker configuration remains the fallback."""
from dataclasses import replace
from datetime import datetime
import re

from .runtime import source_paths


FIELDS = ("archive_only", "media_auto", "media_interval", "media_remove_missing",
          "faces_enabled", "faces_protect_named", "faces_scan_at", "faces_performance")


def local_access(config, headers):
    """Only enable on an explicitly opted-in, loopback-published installation."""
    host = headers.get("Host", "")
    return (config.local_settings
            and bool(re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?", host))
            and not any(h in headers for h in ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host"))
            and headers.get("Origin") in (None, "http://" + host, "https://" + host))


def effective(config, store):
    overrides = store.preferences()["overrides"]
    return replace(config, **overrides) if overrides else config


def describe(config, store):
    state = store.preferences()
    defaults = {key: getattr(config, key) for key in FIELDS}
    paths = source_paths(config.media_dirs)
    return {"revision": state["revision"], "defaults": defaults,
            "values": {**defaults, **state["overrides"]},
            "libraries": list(paths) if isinstance(config.media_dirs, tuple) else [p.strip() for p in paths],
            "timezone": config.default_recording_tz, "last_scan": store.get_meta("media_scanned_at")}


def update(config, store, body):
    if not isinstance(body, dict) or set(body) != {"revision", "values"} or type(body["revision"]) is not int:
        raise ValueError("Expected a settings revision and values.")
    values = body["values"]
    if not isinstance(values, dict) or set(values) != set(FIELDS):
        raise ValueError("Unknown or missing settings.")
    overrides = {}
    for key, value in values.items():
        default = getattr(config, key)
        if type(value) is not type(default):
            raise ValueError(f"Invalid type for {key}.")
        if value == default:
            continue
        if key == "media_interval" and not 30 <= value <= 2592000:
            raise ValueError("Choose a scan interval between 30 seconds and 30 days.")
        if key == "faces_scan_at" and value and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Enter a face scan time in HH:MM format.")
        overrides[key] = value
    store.save_preferences(body["revision"], overrides)
    return describe(config, store)


def scan_due(config, last_scan, now):
    if not config.media_auto:
        return False
    if not last_scan:
        return True
    return now - datetime.fromisoformat(last_scan).timestamp() >= max(30, config.media_interval)
