"""Random mid-match events, snacks thrown by the audience (you!), and the overtime wall squeeze."""
import math
import random

import pygame

from .config import ARENA_RECT, WHITE, WEED_GREEN, HP_GREEN
from .audio import SFX_EVENT, SFX_COIN, SFX_HEAL, SFX_WEED, SFX_ALARM, SFX_SUPER
from .effects import FloatingPopup, Particle
from .juice import BigText, METER_MAX, say, name_of, glow, Shock
from .stages import FULL, star_poly
from .scene import draw_shadow
from .assets import ASSETS


def _spot(m=45):
    return (random.uniform(ARENA_RECT.left + m, ARENA_RECT.right - m), random.uniform(ARENA_RECT.top + m, ARENA_RECT.bottom - m))


class Pickup:
    """Falls in, then the first ball to touch it gets it. Kinds: SNACK, COIN, WEED, BIG."""
    def __init__(self, kind, x, y, delay=0.0, life=9.0):
        self.kind, self.x, self.y, self.delay, self.life = kind, x, y, delay, life
        self.drop, self.t, self.alive, self.radius = 1.0, random.uniform(0, 6), True, 19
        self.v = random.randrange(3)

    def update(self, dt, fighters, world):
        if self.delay > 0:
            self.delay -= dt
            return
        self.t += dt
        self.drop = max(0.0, self.drop - dt * 2.6)
        self.life -= dt
        if self.life <= 0:
            self.alive = False
        if self.drop > 0.1:
            return
        for f in fighters:
            if f.alive and not f.in_air and not f.hidden and math.hypot(f.x - self.x, f.y - self.y) < self.radius + f.radius:
                self.alive = False
                self.take(f, world)
                return

    def take(self, f, world):
        team, pop = f.team_ref, None
        if self.kind == "SNACK":
            f.hp = min(f.max_hp, f.hp + 14)
            pop, col = "+14 yum!", HP_GREEN
            SFX_HEAL.play()
            if team:
                team.stats["snacks"] += 1
        elif self.kind == "COIN":
            pop, col = "+SUPER", (240, 176, 50)
            SFX_COIN.play()
            if team:
                team.meter = min(METER_MAX, team.meter + 7)
        elif self.kind == "WEED":
            pop, col = "pulled!", WEED_GREEN
            f.hp = min(f.max_hp, f.hp + 4)
            SFX_WEED.play()
            ev = world.get("event")
            if ev and team and "score" in ev:
                ev["score"][team] = ev["score"].get(team, 0) + 1
        else:
            pop, col = "HUGE!", (235, 90, 110)
            SFX_SUPER.play()
            f.big = 9.0
            f.big_r = f.radius
            f.radius = int(f.radius * 1.55)
            f.big_to = f.radius
            f.boost *= 1.4
            f.clamp_to_walls()
            world["effects"].append(Shock(f.x, f.y, 120, (255, 130, 140)))
            say(world, f"{name_of(f)} got HUGE!", (255, 150, 150))
        world["popups"].append(FloatingPopup(f.x, f.y - 40, pop, col, WHITE, 19, 0.9))
        for _ in range(6):
            world["particles"].append(Particle(self.x, self.y, col, 130))

    def draw(self, surf):
        if self.delay > 0 or (self.life < 2 and int(self.life * 8) % 2):
            return
        x, y = int(self.x), int(self.y - self.drop ** 2 * 330 + math.sin(self.t * 4) * 3)
        draw_shadow(surf, self.x, self.y, 19)
        if self.kind == "SNACK":
            food = ASSETS.get("FOOD")
            if food:
                surf.blit(food, food.get_rect(center=(x, y)))
            else:
                SNACKS[self.v](surf, x, y)
        elif self.kind == "COIN":
            w = max(3, int(13 * abs(math.cos(self.t * 5))))
            pygame.draw.ellipse(surf, (255, 206, 72), (x - w, y - 14, w * 2, 28))
            pygame.draw.ellipse(surf, (178, 118, 34), (x - w, y - 14, w * 2, 28), 2)
            if w > 6:
                star_poly(surf, x, y, 6, (255, 246, 190), 0, None)
        elif self.kind == "WEED":
            for a in (-0.55, 0, 0.55):
                pygame.draw.line(surf, (70, 130, 66), (x, y + 12), (x + math.sin(a + math.sin(self.t * 3) * 0.12) * 26, y - 14), 6)
                pygame.draw.line(surf, WEED_GREEN, (x, y + 12), (x + math.sin(a + math.sin(self.t * 3) * 0.12) * 26, y - 14), 3)
        else:
            for k in range(6):
                star_poly(surf, x + math.cos(self.t * 2 + k * 1.047) * 27, y + math.sin(self.t * 2 + k * 1.047) * 27, 5, (255, 220, 110), 0, None)
            pygame.draw.rect(surf, (255, 246, 226), (x - 7, y, 14, 16), border_radius=5)
            pygame.draw.ellipse(surf, (240, 84, 104), (x - 19, y - 17, 38, 24))
            pygame.draw.ellipse(surf, (110, 40, 60), (x - 19, y - 17, 38, 24), 2)
            for dx, dy in ((-8, -7), (3, -11), (10, -4)):
                pygame.draw.circle(surf, WHITE, (x + dx, y + dy), 3)


def _riceball(s, x, y):
    pts = [(x, y - 16), (x + 17, y + 12), (x - 17, y + 12)]
    pygame.draw.polygon(s, (92, 80, 96), pts, 9)
    pygame.draw.polygon(s, WHITE, pts)
    pygame.draw.polygon(s, WHITE, pts, 5)
    pygame.draw.rect(s, (52, 66, 60), (x - 7, y + 2, 14, 13), border_radius=2)


def _dango(s, x, y):
    pygame.draw.line(s, (178, 132, 84), (x - 14, y + 18), (x + 12, y - 16), 3)
    for i, c in enumerate(((255, 170, 190), (255, 252, 240), (160, 206, 126))):
        p = (int(x + 9 - i * 9), int(y - 12 + i * 11))
        pygame.draw.circle(s, c, p, 9)
        pygame.draw.circle(s, (100, 80, 90), p, 9, 2)


def _pudding(s, x, y):
    pts = [(x - 11, y - 10), (x + 11, y - 10), (x + 16, y + 11), (x - 16, y + 11)]
    pygame.draw.ellipse(s, (222, 232, 246), (x - 22, y + 6, 44, 12))
    pygame.draw.polygon(s, (255, 214, 112), pts)
    pygame.draw.polygon(s, (142, 84, 44), [(x - 11, y - 10), (x + 11, y - 10), (x + 13, y - 3), (x + 4, y - 1), (x - 5, y - 4), (x - 13, y - 2)])
    pygame.draw.polygon(s, (100, 72, 60), pts, 2)


SNACKS = (_riceball, _dango, _pudding)

EVENTS = {
    "WEEDING TIME!": ("pull the most weeds for a full SUPER", (126, 206, 104)),
    "PAYDAY!": ("coins charge the SUPER bar", (255, 206, 80)),
    "SNACK PARTY!": ("eat up, everyone", (255, 160, 184)),
    "FEVER!": ("attack bars go crazy", (255, 124, 92)),
    "MYSTERY MUSHROOM!": ("whoever grabs it gets HUGE", (240, 96, 120)),
}
FIRST_EVENT, EVENT_GAP, OVERTIME = 9.0, 15.0, 55.0


def start_event(world, name=None):
    last = world.get("last_event")
    name = name or random.choice([e for e in EVENTS if e != last])
    world["last_event"] = name
    sub, col = EVENTS[name]
    ev = world["event"] = {"name": name, "t": 9.0, "col": col}
    world["effects_top"].append(BigText(name, col, FULL.top + 120, 50, 1.7, sub))
    SFX_EVENT.play()
    say(world, name + " " + sub, col)
    P = world["pickups"]
    if name == "WEEDING TIME!":
        ev["score"] = {}
        P += [Pickup("WEED", *_spot(), delay=random.uniform(0, 1.0), life=8.0) for _ in range(16)]
    elif name == "PAYDAY!":
        P += [Pickup("COIN", *_spot(), delay=random.uniform(0, 3.0), life=5.5) for _ in range(22)]
    elif name == "SNACK PARTY!":
        P += [Pickup("SNACK", *_spot(), delay=random.uniform(0, 2.0), life=6.5) for _ in range(9)]
    elif name == "FEVER!":
        ev["t"] = 6.0
    else:
        P.append(Pickup("BIG", *_spot(120), life=9.0))


def throw_snack(world, x, y):
    world["pickups"].append(Pickup("SNACK", max(FULL.left + 25, min(FULL.right - 25, x)), max(FULL.top + 25, min(FULL.bottom - 25, y)), life=7))
    SFX_WEED.play()


def step_events(world, teams, fighters, dt):
    for p in world["pickups"]:
        p.update(dt, fighters, world)
    world["pickups"] = [p for p in world["pickups"] if p.alive]
    if world.get("demo"):
        return
    ev = world.get("event")
    fever = bool(ev and ev["name"] == "FEVER!")
    for f in fighters:
        f.fever = 2.4 if fever else 1.0
        if getattr(f, "big", 0) > 0:
            f.big -= dt
            if f.big <= 0:
                f.boost /= 1.4
                if f.radius == f.big_to:   # (Chiikabu may have changed form meanwhile)
                    f.radius = f.big_r
    if ev:
        ev["t"] -= dt
        if ev["t"] <= 0:
            if ev.get("score"):
                best = max(ev["score"], key=ev["score"].get)
                best.meter = METER_MAX
                say(world, f"{best.info['name']} wins the weeding! SUPER READY!", (150, 224, 120))
            world["event"] = None
            world["next_event"] = EVENT_GAP
    else:
        world["next_event"] -= dt
        if world["next_event"] <= 0 and not world.get("super"):
            start_event(world)
    # overtime: the walls close in and everything hurts more
    t = world["time"] - OVERTIME
    if t > 0:
        if not world.get("overtime"):
            world["overtime"] = True
            SFX_ALARM.play()
            world["effects_top"].append(BigText("OVERTIME!", (255, 104, 104), FULL.centery, 64, 1.6, "the walls are closing in!"))
            say(world, "OVERTIME! The walls are closing in!", (255, 130, 130))
        world["shrink"] = min(1.0, t / 28.0)
        world["rage"] = 1.0 + min(1.5, t / 24.0)


def shrunk_rect(world):
    k = world.get("shrink", 0.0)
    r = FULL.inflate(-int(FULL.width * 0.40 * k), -int(FULL.height * 0.44 * k))
    r.center = FULL.center
    return r


_STRIPES = {}


def draw_walls(surf, world, t):
    if world.get("shrink", 0) <= 0:
        return
    r = shrunk_rect(world)
    if "s" not in _STRIPES:
        s = pygame.Surface((FULL.width + 48, FULL.height), pygame.SRCALPHA)
        s.fill((120, 26, 52, 178))
        for x in range(-FULL.height, FULL.width + 48, 48):
            pygame.draw.polygon(s, (255, 92, 96, 150), [(x, FULL.height), (x + 24, FULL.height), (x + 24 + FULL.height, 0), (x + FULL.height, 0)])
        _STRIPES["s"] = s
    s, off = _STRIPES["s"], int(t * 30) % 48
    for a in (pygame.Rect(FULL.left, FULL.top, FULL.width, r.top - FULL.top), pygame.Rect(FULL.left, r.bottom, FULL.width, FULL.bottom - r.bottom),
              pygame.Rect(FULL.left, r.top, r.left - FULL.left, r.height), pygame.Rect(r.right, r.top, FULL.right - r.right, r.height)):
        if a.width > 0 and a.height > 0:
            surf.blit(s, a.topleft, (a.x - FULL.left + off, a.y - FULL.top, a.width, a.height))
    pygame.draw.rect(surf, (255, 236, 200), r, 4, border_radius=10)
    pygame.draw.rect(surf, (214, 50, 74), r.inflate(6, 6), 3, border_radius=12)
