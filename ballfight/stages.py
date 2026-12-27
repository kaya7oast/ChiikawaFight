"""CLASSIC (plain arena, nothing special, the default) + five themed stages with weather and a hazard each."""
import math
import os
import random

import pygame

from .config import ASSET_DIR, ARENA_RECT, WIDTH, HEIGHT, WHITE
from .audio import SFX_BOING, SFX_WHOOSH, SFX_BOOM, SFX_WARN, SFX_SPLASH
from .juice import Shock, HitSpark, glow, say

FULL = ARENA_RECT.copy()

STAGES = {
    "CLASSIC": {"file": None, "note": None},
    "MEADOW": {"file": "meadow", "border": (96, 140, 84), "rim": (228, 250, 205), "note": "bouncy mushrooms"},
    "MOONLIGHT": {"file": "night", "border": (38, 38, 88), "rim": (255, 214, 130), "note": "falling stars"},
    "SEASIDE": {"file": "beach", "border": (190, 138, 84), "rim": (255, 250, 230), "note": "giant beach ball"},
    "AUTUMN": {"file": "autumn", "border": (146, 80, 50), "rim": (255, 226, 160), "note": "wind gusts"},
    "SNOWFALL": {"file": "snow", "border": (92, 122, 186), "rim": (255, 255, 255), "note": "rolling snowballs"},
}
THEMED = [k for k, v in STAGES.items() if v["file"]]   # what RANDOM picks from
_CACHE = {}


def load_stage(name):
    """-> (background, arena surface with alpha, arena topleft)"""
    if name in _CACHE:
        return _CACHE[name]
    st = STAGES[name]
    if st["file"] is None:
        from .scene import build_background, build_arena
        _CACHE[name] = (build_background(), *build_arena())
        return _CACHE[name]
    try:
        d = os.path.join(ASSET_DIR, "stages")
        bg = pygame.image.load(os.path.join(d, st["file"] + "_bg.jpg")).convert()
        fl = pygame.image.load(os.path.join(d, st["file"] + "_floor.jpg")).convert_alpha()
    except Exception as e:
        print(f"[Stage Warning] {name}: {e}")
        from .scene import build_background, build_arena
        _CACHE[name] = (build_background(), *build_arena())
        return _CACHE[name]
    mask = pygame.Surface(fl.get_size(), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=18)
    fl.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    pad = 14
    s = pygame.Surface((FULL.width + pad * 2, FULL.height + pad * 2), pygame.SRCALPHA)
    for i in range(6):
        pygame.draw.rect(s, (20, 16, 40, 16), (pad - 5 + i, pad + 1 + i, FULL.width + 10 - i * 2, FULL.height + 10 - i * 2), border_radius=22)
    s.blit(fl, (pad, pad))
    r = pygame.Rect(pad, pad, FULL.width, FULL.height)
    pygame.draw.rect(s, st["border"], r.inflate(6, 6), 7, border_radius=21)
    pygame.draw.rect(s, st["rim"], r.inflate(-7, -7), 2, border_radius=15)
    _CACHE[name] = (bg, s, (FULL.left - pad, FULL.top - pad))
    return _CACHE[name]


# ---------------------------------------------------------------- weather
class Weather:
    def __init__(self, stage, n=22):
        self.stage = stage
        self.p = [self._new(True) for _ in range(n)] if STAGES[stage]["file"] else []
        self.t = 0.0

    def _new(self, anywhere=False):
        r = random
        return [r.uniform(0, WIDTH), r.uniform(0, HEIGHT) if anywhere else -12, r.uniform(0.6, 1.3), r.uniform(0, 6)]

    def update(self, dt, wind=0.0):
        self.t += dt
        if not self.p:
            return
        fall = {"MEADOW": 34, "AUTUMN": 60, "SNOWFALL": 52, "SEASIDE": -30, "MOONLIGHT": 0}[self.stage]
        for q in self.p:
            q[0] += (math.sin(self.t * 1.3 + q[3]) * 24 + 10 + wind) * dt * q[2]
            q[1] += (fall * q[2] + (math.cos(self.t + q[3] * 2) * 16 if fall == 0 else 0)) * dt
            q[0] %= WIDTH
            if q[1] > HEIGHT + 12:
                q[1] = -12
            elif q[1] < -14:
                q[1] = HEIGHT + 10

    def draw(self, surf):
        k = self.stage
        for x, y, s, ph in self.p:
            x, y = int(x), int(y)
            if k == "SNOWFALL":
                pygame.draw.circle(surf, WHITE, (x, y), int(3 * s) + 1)
            elif k == "MOONLIGHT":
                pw = 0.5 + 0.5 * math.sin(self.t * 2.4 + ph * 3)
                glow(surf, x, y, 24, (235, 240, 130), max(0.15, pw))
            elif k == "SEASIDE":
                pygame.draw.circle(surf, (235, 252, 255), (x, y), int(6 * s), 1)
                pygame.draw.circle(surf, WHITE, (x - 2, y - 2), 1)
            else:
                col = (255, 186, 208) if k == "MEADOW" else ((233, 110, 54), (246, 178, 66), (212, 78, 58))[int(ph * 10) % 3]
                a = self.t * 1.7 + ph
                dx, dy = math.cos(a) * 6 * s, math.sin(a) * 6 * s
                n = 0.35 + 0.65 * abs(math.sin(a * 1.3))
                pygame.draw.polygon(surf, col, [(x - dx, y - dy), (x - dy * 0.5 * n, y + dx * 0.5 * n), (x + dx, y + dy), (x + dy * 0.5 * n, y - dx * 0.5 * n)])


# ---------------------------------------------------------------- stage toys (world["stage"], update sees ALL fighters)
def _free(f):
    return f.alive and not f.in_air and not f.grabbed_by and not f.hidden


class Mushroom:
    def __init__(self, x, y, col):
        self.x, self.y, self.col = x, y, col
        self.radius, self.wob, self.cd = 25, 0.0, {}
        self.alive = True

    def update(self, dt, fighters, world):
        self.wob = max(0.0, self.wob - dt)
        self.x = max(ARENA_RECT.left + 30, min(ARENA_RECT.right - 30, self.x))
        self.y = max(ARENA_RECT.top + 30, min(ARENA_RECT.bottom - 30, self.y))
        for f in fighters:
            self.cd[f] = self.cd.get(f, 0) - dt
            d = math.hypot(f.x - self.x, f.y - self.y)
            if _free(f) and self.cd[f] <= 0 and 0 < d < self.radius + f.radius:
                self.cd[f], self.wob, f.squash = 0.5, 0.45, 0.25
                nx, ny = (f.x - self.x) / d, (f.y - self.y) / d
                f.apply_knockback(nx * 900, ny * 900)
                f.vx, f.vy = nx * f.base_speed, ny * f.base_speed
                SFX_BOING.play()
                world["effects"].append(Shock(self.x, self.y, 52, self.col, 0.3))

    def draw(self, surf):
        k = 1 + math.sin(self.wob * 40) * self.wob * 0.7
        w, h = int(60 * k), int(38 / k)
        x, y = int(self.x), int(self.y)
        pygame.draw.ellipse(surf, (90, 130, 80), (x - 26, y + 12, 52, 14))
        pygame.draw.rect(surf, (255, 246, 226), (x - 10, y - 2, 20, 24), border_radius=8)
        cap = pygame.Rect(x - w // 2, y - h + 8, w, h)
        pygame.draw.ellipse(surf, self.col, cap)
        pygame.draw.ellipse(surf, (92, 60, 78), cap, 3)
        for dx, dy, r in ((-0.26, 0.42, 5), (0.04, 0.26, 6), (0.28, 0.5, 4)):
            pygame.draw.circle(surf, WHITE, (int(cap.centerx + dx * w), int(cap.y + dy * h)), r)


class StarFall:
    def __init__(self):
        self.timer, self.stars, self.alive = 5.0, [], True

    def update(self, dt, fighters, world):
        self.timer -= dt
        if self.timer <= 0:
            self.timer = random.uniform(4.5, 7.0)
            for i in range(random.choice((1, 2, 3))):
                self.stars.append([random.uniform(ARENA_RECT.left + 50, ARENA_RECT.right - 50),
                                   random.uniform(ARENA_RECT.top + 50, ARENA_RECT.bottom - 50), 1.3 + i * 0.25])
        for s in self.stars:
            s[2] -= dt
            if s[2] <= 0:
                SFX_BOOM.play()
                world["shake"] = max(world["shake"], 7)
                world["effects"].append(Shock(s[0], s[1], 84, (255, 226, 120)))
                world["effects_top"].append(HitSpark(s[0], s[1], 240, "yellow", 0.4))
                for f in fighters:
                    if _free(f) and math.hypot(f.x - s[0], f.y - s[1]) < 62 + f.radius:
                        f.receive_damage(12.0, None, world)
        self.stars = [s for s in self.stars if s[2] > 0]

    def draw(self, surf):
        for x, y, t in self.stars:
            r = int(62 * min(1, 1.6 - t))
            if r > 3:
                pygame.draw.circle(surf, (255, 220, 120), (int(x), int(y)), r, 3)
                pygame.draw.circle(surf, (255, 246, 200), (int(x), int(y)), max(2, int(62 * (1 - min(1, t)))), 2)

    def draw_top(self, surf):
        for x, y, t in self.stars:
            if t < 0.7:
                sx, sy = x + t * 420, y - t * 900
                for k in range(6):
                    glow(surf, sx + k * 11, sy - k * 24, 40 - k * 5, (255, 220, 130), 1 - k * 0.14)
                star_poly(surf, sx, sy, 17, (255, 236, 150), t * 14)


def star_poly(surf, x, y, r, col, rot=0.0, ink=(120, 90, 50)):
    pts = [(x + math.cos(rot + i * math.pi / 5 - math.pi / 2) * (r if i % 2 == 0 else r * 0.48),
            y + math.sin(rot + i * math.pi / 5 - math.pi / 2) * (r if i % 2 == 0 else r * 0.48)) for i in range(10)]
    pygame.draw.polygon(surf, col, pts)
    if ink:
        pygame.draw.polygon(surf, ink, pts, 2)


class BeachBall:
    COLS = [(255, 118, 118), WHITE, (90, 176, 240), WHITE, (255, 212, 90), WHITE]

    def __init__(self):
        self.x, self.y = ARENA_RECT.centerx, ARENA_RECT.top + 70
        self.vx, self.vy = random.choice((-1, 1)) * 150.0, 130.0
        self.radius, self.rot, self.cd, self.alive = 36, 0.0, {}, True

    def update(self, dt, fighters, world):
        self.x += self.vx * dt
        self.y += self.vy * dt
        sp = math.hypot(self.vx, self.vy)
        self.rot += self.vx * dt / self.radius
        k = math.exp(-0.45 * dt) if sp > 130 else 1.0
        self.vx, self.vy = self.vx * k, self.vy * k
        r = self.radius
        if self.x < ARENA_RECT.left + r or self.x > ARENA_RECT.right - r:
            self.vx = -self.vx
        if self.y < ARENA_RECT.top + r or self.y > ARENA_RECT.bottom - r:
            self.vy = -self.vy
        self.x = max(ARENA_RECT.left + r, min(ARENA_RECT.right - r, self.x))
        self.y = max(ARENA_RECT.top + r, min(ARENA_RECT.bottom - r, self.y))
        for f in fighters:
            self.cd[f] = self.cd.get(f, 0) - dt
            d = math.hypot(self.x - f.x, self.y - f.y)
            if _free(f) and 0 < d < r + f.radius and self.cd[f] <= 0:
                self.cd[f] = 0.35
                nx, ny = (self.x - f.x) / d, (self.y - f.y) / d
                if sp > 330:
                    f.receive_damage(min(16, sp / 48), getattr(self, "last", None) if getattr(self, "last", None) is not f else None, world)
                    f.apply_knockback(-nx * sp * 1.1, -ny * sp * 1.1)
                push = min(780, sp * 0.5 + math.hypot(f.vx + f.kb_vx, f.vy + f.kb_vy) * 1.25)
                self.vx, self.vy, self.last = nx * push, ny * push, f
                f.squash = 0.2
                SFX_BOING.play()

    def draw(self, surf):
        x, y, r = int(self.x), int(self.y), self.radius
        pygame.draw.ellipse(surf, (205, 168, 110), (x - r, y + r - 10, r * 2, 16))
        for i, c in enumerate(self.COLS):
            a0 = self.rot + i * math.tau / 6
            pygame.draw.polygon(surf, c, [(x, y)] + [(x + math.cos(a0 + k * 0.2094) * r, y + math.sin(a0 + k * 0.2094) * r) for k in range(6)])
        pygame.draw.circle(surf, WHITE, (x, y), 7)
        pygame.draw.circle(surf, (96, 76, 96), (x, y), r, 3)
        pygame.draw.arc(surf, WHITE, (x - r + 7, y - r + 7, r * 2 - 14, r * 2 - 14), 1.8, 2.9, 4)


class Gusts:
    def __init__(self):
        self.timer, self.left, self.dir, self.alive, self.t = 6.0, 0.0, 1, True, 0.0

    def update(self, dt, fighters, world):
        self.t += dt
        if self.left > 0:
            self.left -= dt
            for f in fighters:
                if _free(f):
                    f.x += self.dir * 150 * dt
                    f.clamp_to_walls()
            for p in world["projectiles"]:
                if hasattr(p, "vx"):
                    p.vx += self.dir * 260 * dt
        else:
            self.timer -= dt
            if self.timer <= 0:
                self.timer, self.left, self.dir = random.uniform(6, 9), 1.7, random.choice((-1, 1))
                SFX_WHOOSH.play()
                say(world, "Whoa, that wind!", (255, 214, 150))
        world["wind"] = self.dir * 420 * min(1, self.left) if self.left > 0 else 0

    def draw_top(self, surf):
        if self.left <= 0:
            return
        for i in range(12):
            y = FULL.top + 24 + i * 46
            x = FULL.left + ((self.t * 900 * self.dir + i * 173) % FULL.width)
            ln = 60 + i * 37 % 80
            pts = [(x + k * ln / 5 * self.dir, y + math.sin(k * 0.9 + i) * 5) for k in range(6)]
            pts = [p for p in pts if FULL.collidepoint(p)]
            if len(pts) > 1:
                pygame.draw.lines(surf, (255, 246, 226), False, pts, 2)

    def draw(self, surf):
        pass


class Snowballs:
    def __init__(self):
        self.timer, self.balls, self.alive = 4.0, [], True

    def update(self, dt, fighters, world):
        self.timer -= dt
        if self.timer <= 0:
            self.timer = random.uniform(5, 8)
            d = random.choice((-1, 1))
            y = random.uniform(ARENA_RECT.top + 60, ARENA_RECT.bottom - 60)
            self.balls.append({"x": FULL.left - 20 if d > 0 else FULL.right + 20, "y": y, "d": d, "r": 14.0, "rot": 0.0, "warn": 0.8, "hit": set()})
            SFX_WARN.play()
        for b in self.balls:
            if b["warn"] > 0:
                b["warn"] -= dt
                continue
            b["x"] += b["d"] * 235 * dt
            b["r"] = min(50, b["r"] + 17 * dt)
            b["rot"] += b["d"] * 235 / b["r"] * dt
            for f in fighters:
                if _free(f) and f not in b["hit"] and math.hypot(f.x - b["x"], f.y - b["y"]) < b["r"] + f.radius:
                    b["hit"].add(f)
                    f.receive_damage(5 + b["r"] * 0.2, None, world)
                    f.apply_knockback(b["d"] * 700, random.uniform(-300, 300))
            if b["x"] < FULL.left - 60 or b["x"] > FULL.right + 60:
                b["dead"] = True
        self.balls = [b for b in self.balls if "dead" not in b]

    def draw(self, surf):
        for b in self.balls:
            if b["warn"] > 0:
                x = FULL.left + 16 if b["d"] > 0 else FULL.right - 16
                if int(b["warn"] * 10) % 2:
                    pygame.draw.polygon(surf, (240, 96, 96), [(x - 8 * b["d"], b["y"] - 13), (x + 12 * b["d"], b["y"]), (x - 8 * b["d"], b["y"] + 13)])
                continue
            clip = surf.get_clip()
            surf.set_clip(FULL)
            x, y, r = int(b["x"]), int(b["y"]), int(b["r"])
            pygame.draw.line(surf, (246, 251, 255), (x - b["d"] * 190, y + r * 0.5), (x, y + r * 0.5), max(3, r // 2))
            pygame.draw.circle(surf, (250, 253, 255), (x, y), r)
            for k in range(3):
                a = b["rot"] + k * 2.1
                pygame.draw.circle(surf, (208, 222, 244), (int(x + math.cos(a) * r * 0.55), int(y + math.sin(a) * r * 0.55)), max(2, r // 6))
            pygame.draw.circle(surf, (120, 146, 200), (x, y), r, 3)
            surf.set_clip(clip)


def stage_objects(name):
    c = FULL
    if STAGES[name]["file"] is None:
        return []
    if name == "MEADOW":
        return [Mushroom(c.left + 120, c.top + 130, (255, 122, 136)), Mushroom(c.right - 120, c.bottom - 130, (250, 178, 84)),
                Mushroom(c.right - 120, c.top + 130, (176, 146, 240)), Mushroom(c.left + 120, c.bottom - 130, (110, 190, 236))]
    return [{"MOONLIGHT": StarFall, "SEASIDE": BeachBall, "AUTUMN": Gusts, "SNOWFALL": Snowballs}[name]()]
