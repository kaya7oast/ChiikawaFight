"""
Procedural sound effects (no numpy, so it also runs in the browser build).
Sounds are generated to match whatever format the mixer actually opened with.
"""
import array
import math
import os
import random

import pygame

from .store import SET

pygame.mixer.pre_init(22050, -16, 2, 512)
pygame.init()
print(f"[Audio] mixer opened as {pygame.mixer.get_init()}")


class _Silent:
    def play(self, *a, **k):
        pass


def make_sfx(f0, f1, dur, wave="sine", vol=0.14):
    init = pygame.mixer.get_init()
    if not init:
        return _Silent()
    sr, size, channels = init
    n = int(sr * dur)
    # match the sample format the mixer really opened with (Windows often gives 32-bit float,
    # and an int16 buffer played as float is silent)
    if size == 32:
        code, scale, offset = "f", 1.0, 0.0
    elif size == -32:
        code, scale, offset = "i", 2147483647, 0
    elif size == 16:
        code, scale, offset = "H", 32767, 32768
    elif size == 8:
        code, scale, offset = "B", 127, 128
    elif size == -8:
        code, scale, offset = "b", 127, 0
    else:
        code, scale, offset = "h", 32767, 0
    buf = array.array(code)
    phase = 0.0
    for i in range(n):
        t = i / n
        freq = f0 + (f1 - f0) * t
        phase += 2 * math.pi * freq / sr
        if wave == "square":
            s = 1.0 if math.sin(phase) >= 0 else -1.0
        elif wave == "noise":
            s = random.uniform(-1, 1)
        else:
            s = math.sin(phase)
        v = s * (1.0 - t * 0.99) * vol * scale + offset
        if code != "f":
            v = int(v)
        for _ in range(channels):
            buf.append(v)
    try:
        return pygame.mixer.Sound(buffer=buf.tobytes())
    except Exception:
        return _Silent()


SFX_BOUNCE = make_sfx(250, 200, 0.04, "sine", 0.07)
SFX_WEED = make_sfx(520, 880, 0.12, "sine", 0.14)
SFX_CHARGE = make_sfx(300, 580, 0.12, "square", 0.14)
SFX_SPIN = make_sfx(480, 210, 0.15, "square", 0.15)
SFX_HIT = make_sfx(280, 110, 0.09, "square", 0.18)
SFX_SEED = make_sfx(620, 340, 0.05, "square", 0.12)
SFX_JUMP = make_sfx(280, 680, 0.18, "sine", 0.13)
SFX_SLAM = make_sfx(180, 55, 0.25, "noise", 0.22)
SFX_WARN = make_sfx(740, 880, 0.14, "square", 0.15)
SFX_DEKATSUYO = make_sfx(220, 65, 0.38, "noise", 0.26)
SFX_CAR = make_sfx(140, 320, 0.22, "square", 0.15)
SFX_EXPLODE = make_sfx(160, 40, 0.32, "noise", 0.25)
SFX_COUNTER = make_sfx(880, 440, 0.16, "square", 0.20)
SFX_CLAW = make_sfx(520, 180, 0.08, "noise", 0.18)
SFX_STARE = make_sfx(310, 140, 0.30, "square", 0.20)
SFX_CRAZY = make_sfx(420, 920, 0.20, "square", 0.16)


# ---------------------------------------------------------------- recorded SFX + music (audio/ folder)
AUDIO_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "audio")
SETTINGS = {"mute": False, "track": None}   # mute = the N key: everything off until pressed again


class _Sfx:
    """File sound that can't be spammed (min gap between plays) and respects the settings."""
    group = "sfx"

    def __init__(self, name, fallback=None, gap=0.05):
        self.gap, self.last = gap, -9.0
        try:
            self.snd = pygame.mixer.Sound(os.path.join(AUDIO_DIR, f"sfx_{name}.ogg"))
        except Exception as e:
            print(f"[Audio Warning] sfx_{name}: {e}")
            self.snd = fallback or _Silent()

    def play(self, *a, **k):
        now = pygame.time.get_ticks() / 1000.0
        if SETTINGS["mute"] or not SET[self.group] or now - self.last < self.gap:
            return
        self.last = now
        self.snd.play()


class _Gate:
    """Same mute + spam gate for the generated beeps above."""
    group = "sfx"

    def __init__(self, snd, gap=0.04):
        self.snd, self.gap, self.last = snd, gap, -9.0

    play = _Sfx.play


for _k in [k for k in list(globals()) if k.startswith("SFX_")]:
    globals()[_k] = _Gate(globals()[_k])
SFX_HIT = _Sfx("hit", SFX_HIT)
SFX_BOUNCE = _Sfx("bounce", SFX_BOUNCE, 0.06)
SFX_HEAVY = _Sfx("heavy", SFX_SLAM, 0.07)
SFX_KO = _Sfx("ko", SFX_EXPLODE)
SFX_BOING = _Sfx("boing", SFX_JUMP)
SFX_SUPER = _Sfx("super", SFX_CHARGE)
SFX_BOOM = _Sfx("boom", SFX_EXPLODE, 0.09)
SFX_SLASH = _Sfx("slash", SFX_CLAW)
SFX_COIN = _Sfx("coin", SFX_WEED)
SFX_HEAL = _Sfx("heal", SFX_WEED)
SFX_SPLASH = _Sfx("splash", SFX_SLAM, 0.1)
SFX_WHOOSH = _Sfx("whoosh", SFX_SPIN)
SFX_EVENT = _Sfx("event", SFX_WARN)
SFX_ALARM = _Sfx("alarm", SFX_WARN)
SFX_CLICK = _Sfx("click", SFX_SEED)
SFX_CHEER = _Sfx("cheer", None, 0.5)
SFX_PAJAMA_SONG = _Sfx("pajama_song", None, 1.0)
SFX_PAJAMA_SHORT = _Sfx("pajama_short", None, 1.0)
SFX_PAJAMA_SONG.group = SFX_PAJAMA_SHORT.group = "voices"      # they are singing


def _volume():
    return 0.42 if SET["music"] and not SETTINGS["mute"] else 0.0


def duck_music(on):
    """Turn the background music down while somebody sings over it."""
    try:
        pygame.mixer.music.set_volume(min(_volume(), 0.08) if on and SET["voices"] else _volume())
    except Exception:
        pass


def play_music(track, loop=True):
    """menu / battle / boss / victory. Does nothing if that track is already on."""
    if SETTINGS["track"] == track:
        duck_music(False)
        return
    SETTINGS["track"] = track
    try:
        pygame.mixer.music.load(os.path.join(AUDIO_DIR, f"music_{track}.ogg"))
        pygame.mixer.music.set_volume(_volume())
        pygame.mixer.music.play(-1 if loop else 0)
    except Exception as e:
        print(f"[Music Warning] {track}: {e}")


def toggle_mute():
    SETTINGS["mute"] = not SETTINGS["mute"]
    duck_music(False)
