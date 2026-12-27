"""Random mid-match events (EVENTS on/off in the menu) and their pickups."""
import math
import random

import pygame

from .config import ARENA_RECT, WHITE, WEED_GREEN
from .audio import SFX_EVENT, SFX_COIN, SFX_WEED, SFX_SUPER
from .effects import FloatingPopup, Particle
from .juice import BigText, METER_MAX, say, name_of, glow, Shock
from .stages import FULL, star_poly
from .scene import draw_shadow


def _spot(m=45):
    return (random.uniform(ARENA_RECT.left + m, ARENA_RECT.right - m), random.uniform(ARENA_RECT.top + m, ARENA_RECT.bottom - m))


class Pickup:
    """Falls in, then the first ball to touch it gets it. Kinds: COIN, WEED, BIG."""
    def __init__(self, kind, x, y, delay=0.0, life=9.0):
        self.kind, self.x, self.y, self.delay, self.life = kind, x, y, delay, life
        self.drop, self.t, self.alive, self.radius = 1.0, random.uniform(0, 6), True, 19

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
        if self.kind == "COIN":
            pop, col = "+SUPER", (240, 176, 50)
            SFX_COIN.play()
            if team:
                team.meter = min(METER_MAX, team.meter + 7)
        elif self.kind == "WEED":
            pop, col = "pulled!", WEED_GREEN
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
        if self.kind == "COIN":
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


EVENTS = {
    "WEEDING TIME!": ("pull the most weeds for a full SUPER", (126, 206, 104)),
    "PAYDAY!": ("coins charge the SUPER bar", (255, 206, 80)),
    "FEVER!": ("attack bars go crazy", (255, 124, 92)),
    "MYSTERY MUSHROOM!": ("whoever grabs it gets HUGE", (240, 96, 120)),
}
FIRST_EVENT, EVENT_GAP = 9.0, 15.0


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
    elif name == "FEVER!":
        ev["t"] = 6.0
    else:
        P.append(Pickup("BIG", *_spot(120), life=9.0))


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
    elif world["events_on"]:
        world["next_event"] -= dt
        if world["next_event"] <= 0 and not world.get("super"):
            start_event(world)
