"""Fan coins, win streak and settings. save.json on PC, localStorage in the browser build."""
import json
import os
import sys

DEFAULT = {"coins": 200, "streak": 0, "best_streak": 0, "cups": 0, "raids": 0, "matches": 0}
_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save.json")
_KEY = "ballfight_save"
STAKE = 50
RANKS = [(0, "Curious Passerby"), (300, "Weeding Apprentice"), (600, "Snack Supplier"), (1000, "Front Row Regular"),
         (1600, "Certified Superfan"), (2500, "Arena Legend")]


def load():
    data = dict(DEFAULT)
    try:
        if sys.platform == "emscripten":
            import platform
            raw = platform.window.localStorage.getItem(_KEY)
        else:
            with open(_PATH, encoding="utf-8") as f:
                raw = f.read()
        if raw:
            data.update({k: int(v) for k, v in json.loads(str(raw)).items() if k in DEFAULT})
    except Exception:
        pass
    return data


def save(data):
    try:
        raw = json.dumps(data)
        if sys.platform == "emscripten":
            import platform
            platform.window.localStorage.setItem(_KEY, raw)
        else:
            with open(_PATH, "w", encoding="utf-8") as f:
                f.write(raw)
    except Exception as e:
        print(f"[Save Warning] {e}")


def rank(data):
    return [n for c, n in RANKS if data["coins"] >= c][-1]


def settle(data, cheer, winner_side):
    """Pay out the cheer. Returns (coin change, text) or None if you didn't cheer."""
    data["matches"] += 1
    res = None
    if cheer:
        if cheer == winner_side:
            data["streak"] += 1
            data["best_streak"] = max(data["best_streak"], data["streak"])
            gain = STAKE + 10 * min(10, data["streak"] - 1)
            data["coins"] += gain
            res = (gain, "you called it!" if data["streak"] < 2 else f"{data['streak']} in a row!")
        else:
            loss = min(STAKE, data["coins"])
            data["coins"] -= loss
            data["streak"] = 0
            res = (-loss, "better luck next time")
    save(data)
    return res
