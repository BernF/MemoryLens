"""Search the local speech index without reading any source media."""
from contextlib import closing
from difflib import SequenceMatcher
import json
import sqlite3

from . import people_filter
from .media_library import MEDIA_TAPE
from .speech import tokens, catalog, signature
from .vision import _search_catalog


def reader(config):
    return closing(sqlite3.connect(f"file:{config.state}/speech.db?mode=ro", uri=True))


def status(config):
    if not (config.state / "speech.db").exists():
        return {}
    try:
        with reader(config) as db:
            row = db.execute("SELECT data FROM progress").fetchone()
            return json.loads(row[0]) if row else {}
    except sqlite3.OperationalError:
        return {}  # Initializing the index must not interrupt visual status.


def variants(word, vocab):
    """One insertion, deletion, replacement or adjacent transposition."""
    found = {word: 1.0}
    if word in ("da", "the"):
        found["the" if word == "da" else "da"] = .85
    if word.endswith("ing") and len(word) >= 6:
        for stem in (word[:-3], word[:-3] + "e"):
            if stem in vocab:
                found[stem] = .75
    if len(word) >= 4:
        for i in range(len(word) + 1):
            left, right = word[:i], word[i:]
            for other in (left + right[1:], left + right[:2][::-1] + right[2:]):
                if other in vocab:
                    found.setdefault(other, .8)
            for c in "abcdefghijklmnopqrstuvwxyz":
                for other in (left + c + right, left + c + right[1:]):
                    if other in vocab:
                        found.setdefault(other, .8)
    return found


def matches(words, choices):
    """Ordered phrase alignment. Permit an extra or missing word in longer phrases."""
    stream = [(t, i) for i, (_, _, text) in enumerate(words) for t in tokens(text)]
    n = len(choices)
    compact = "".join(next(iter(opts)) for opts in choices)
    hits = []
    for start, (token, first) in enumerate(stream):
        if token not in choices[0] and not (n >= 2 and token in choices[1]):
            continue
        costs = list(range(n + 1))
        best = None
        for j, (term, last) in enumerate(stream[start:start+n+2]):
            if j and words[last][0] - words[stream[start+j-1][1]][1] > 3:
                break
            row = [j + 1]
            for k, options in enumerate(choices):
                row.append(min(costs[k+1] + 1, row[k] + 1, costs[k] + 1 - options.get(term, 0)))
            costs = row
            score = 1 - costs[-1] / n
            if 2 <= n <= 3 and j >= n-2 and score < .72:
                # Handles merged/split words or a short missing interjection.
                fragment = "".join(t for t, _ in stream[start:start+j+1])
                if abs(len(fragment) - len(compact)) <= 3:
                    similarity = SequenceMatcher(None, compact, fragment).ratio()
                    if similarity >= .86:
                        score = similarity
            if score >= .72 and (not best or score > best[0]):
                best = (score, words[first][0], words[last][1],
                        " ".join(w[2] for w in words[max(0, first-3):last+4]))
        if best:
            if hits and best[1] < hits[-1][2] + .5:
                if best[0] > hits[-1][0]:
                    hits[-1] = best
            else:
                hits.append(best)
    return sorted(hits, key=lambda x: -x[0])


def search(config, store, p, vision_call):
    query = tokens(p["speech"])
    if not query or len(query) > 24 or any(len(t) > 64 for t in query):
        raise ValueError("Enter 1–24 English words")
    ws = p["workspace"]
    groups, mode = people_filter.parse(p)
    groups = groups + [[int(pid)] for pid in p.get("with", [])]
    excluded = store.matching_scenes(ws, [p["without"]]) if p.get("without") else set()
    kinds = set(p.get("kinds") or ["video", "dvd"]) & {"video", "dvd"}
    rows = catalog(config)
    with reader(config) as db:
        vocab = {r[0] for r in db.execute("SELECT DISTINCT term FROM terms")}
        choices = [variants(t, vocab) for t in query]
        # Any surviving alignment must contain one of the first two terms.
        terms = sorted(set().union(*choices[:2]))
        keys = {(MEDIA_TAPE, str(mid)) for mid, in db.execute(
            "SELECT DISTINCT id FROM terms WHERE term IN (SELECT value FROM json_each(?))",
            (json.dumps(terms),)) if mid in rows and rows[mid]["workspace"] == ws} - excluded
        if groups:
            keys &= store.matching_scenes(ws, groups)
        cat = _search_catalog(config, store, ws, keys, kinds, p.get("date_from") or "", p.get("date_to") or "")
        keys = {k for k in keys if k in cat and cat[k]["kind"] in kinds}
        visual = {}
        if keys and (p.get("q") or p.get("tags") or p.get("not_tags")):
            # Visual criteria apply to the video. Speech determines playback time.
            params = dict(p, kinds=sorted(kinds), limit=len(rows), people_groups=[], **{"with": []})
            params.pop("speech")
            params.pop("_film", None)
            visual = {(r["tape_id"], r["scene_id"]): r for r in vision_call("/search", params)["results"]}
            keys &= visual.keys()
        people = store.face_scene_people(workspace=ws, keys=keys)
        results = []
        for key in keys:
            mid = int(key[1])
            row = db.execute("SELECT words FROM clips WHERE id=? AND sig=?", (mid, signature(rows[mid]))).fetchone()
            if not row:
                continue
            hits = matches(json.loads(row[0]), choices)
            here = people.get(key, {})
            if groups and mode != "recording":
                spans = people_filter.spans(groups, mode, here)
                pad = 10 if mode == "moment" else 0
                hits = [h for h in hits if any(a-pad < h[2] and b+pad > h[1] for a, b in spans)]
            if not hits:
                continue
            item = cat[key]
            end = item["duration"] or float("inf")
            if p.get("_film"):
                # Film timing adds the chosen before/after padding exactly once.
                moments = [[max(0, a), min(end, b)] for _, a, b, _ in hits]
                if groups and mode == "strict":
                    moments = [[max(a, x), min(b, y)] for a, b in moments for x, y in spans
                               if max(a, x) < min(b, y)]
                results.append(dict(tape_id=key[0], scene_id=key[1], date=item["date"], time=item["time"],
                                    score=hits[0][0], moments=moments))
                continue
            results.append(dict(tape_id=key[0], scene_id=key[1], kind=item["kind"], date=item["date"],
                                time=item["time"], label=item["label"], name=item["name"], media_id=mid,
                                media_kind="video", duration=item["duration"], score=round(hits[0][0], 3),
                                people=sorted(here, key=lambda pid: -len(here[pid]))[:8],
                                tags=visual.get(key, {}).get("tags", []),
                                moments=[[max(0, a-1), min(end, b+2)] for _, a, b, _ in hits[:12]],
                                snippets=[text for _, _, _, text in hits[:12]]))
    if p.get("_film"):
        return {"results": results}
    results.sort(key=lambda r: (r["date"] or "9999", r["time"] or "", r["media_id"]))
    if p.get("sort") != "date":
        results.sort(key=lambda r: -r["score"])
    return dict(total=len(results), photos=0, videos=len(results), results=results[:int(p.get("limit") or 300)])
