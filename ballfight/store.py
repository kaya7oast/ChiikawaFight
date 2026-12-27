"""Saved settings + win records. save.json on PC, localStorage in the browser build."""
import json
import os
import sys

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save.json")
_KEY = "ballfight_save"
SET = {"stage": "CLASSIC", "events": False, "music": True, "sfx": False, "voices": True, "shake": True, "numbers": True, "calm": False}
STATS = {}     # mode -> roster key -> [fights, wins]
MODES = ("1v1", "2v2", "FFA", "CUP")   # RAID is lopsided on purpose, so it does not count


def load():
    try:
        if sys.platform == "emscripten":
            import platform
            raw = platform.window.localStorage.getItem(_KEY)
        else:
            with open(_PATH, encoding="utf-8") as f:
                raw = f.read()
        data = json.loads(str(raw))
        for k, v in data.get("settings", {}).items():
            if data.get("v", 1) < 2 and k == "events":
                continue      # saved before random events became off by default
            if k in SET and isinstance(v, type(SET[k])):
                SET[k] = v
        for m, rows in data.get("stats", {}).items():
            if m in MODES:
                STATS[m] = {k: [int(v[0]), int(v[1])] for k, v in rows.items()}
    except Exception:
        pass    # first run, or a broken file: start fresh


def save():
    try:
        raw = json.dumps({"v": 2, "settings": SET, "stats": STATS})
        if sys.platform == "emscripten":
            import platform
            platform.window.localStorage.setItem(_KEY, raw)
        else:
            with open(_PATH, "w", encoding="utf-8") as f:
                f.write(raw)
    except Exception as e:
        print(f"[Save Warning] {e}")


def record(mode, winners, everyone):
    """winners / everyone: lists of roster keys."""
    if mode not in MODES:
        return
    rows = STATS.setdefault(mode, {})
    left = list(winners)
    for k in everyone:
        r = rows.setdefault(k, [0, 0])
        r[0] += 1
        if k in left:
            left.remove(k)
            r[1] += 1
    save()


def tally(key, mode=None):
    """-> (fights, wins) for one fighter, in one mode or all of them."""
    f = w = 0
    for m in ([mode] if mode else MODES):
        r = STATS.get(m, {}).get(key, (0, 0))
        f, w = f + r[0], w + r[1]
    return f, w


def reset_stats():
    STATS.clear()
    save()
