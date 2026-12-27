"""Shared people filters for Search and films. End times are exclusive."""
from __future__ import annotations


def parse(options):
    groups = options.get("people_groups", [])
    mode = options.get("people_mode", "moment")
    if mode not in ("recording", "moment", "strict"):
        raise ValueError("Unknown video matching mode")
    if not isinstance(groups, list) or any(not isinstance(g, list) or not g for g in groups):
        raise ValueError("Choose at least one person in each group")
    ids = [p for group in groups for p in group]
    if any(type(p) is not int or p <= 0 for p in ids) or len(ids) != len(set(ids)):
        raise ValueError("Choose each person only once")
    return groups, mode


def spans(groups, mode, here):
    """Union alternatives in each group, then intersect the detected seconds."""
    seconds = None
    for group in groups:
        found = {t for pid in group for t in here.get(pid, ())}
        if seconds is None:
            seconds = found
        elif mode == "recording":
            if not found:
                return []
            seconds.update(found)
        else:
            seconds.intersection_update(found)
        if not seconds:
            return []
    out = []
    for t in sorted(seconds or ()):
        if out and t == out[-1][1]:
            out[-1][1] = t + 1
        else:
            out.append([t, t + 1])
    return out


def counts(kinds):
    kinds = list(kinds)
    photos = kinds.count("photo")
    return {"photos": photos, "videos": len(kinds) - photos}
