"""
Goblins (4 x 100 HP, one shared 1.8s attack bar) - thieves
- ROB: two of them dart in, 9 dmg each, and pinch 9 SUPER from the target's bar. Then they leg it.
- GANG UP: everyone piles on for a second (4 dmg a bite) and the victim's attack bar crawls.
- ROCKS: each lobs a stone at a marked spot (10 dmg).
- Passive SCATTER: right after stealing they run 60% faster and take 30% less damage.
- Passive REVENGE: when one goblin falls, a random survivor heals 25.
Pictures: goblin.png for all four, or goblin_1.png ... goblin_4.png.
"""
import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from ..drawing import *
from ..juice import METER_MAX, Shock
from ..registry import register_sprite, register_roster
from .squad import SquadMember, SquadTeam

GOB = (112, 172, 96)
TYPES = [f"GOBLIN_{i}" for i in range(1, 5)]


def draw_sack(surf, x, y, s=1.0):
    x, y, r = int(x), int(y), int(11 * s)
    for c, k in (((84, 58, 44), 2), ((196, 150, 100), 0)):
        pygame.draw.circle(surf, c, (x, y), r + k)
        pygame.draw.polygon(surf, c, [(x - r // 2 - k, y - r - 5 - k), (x + r // 2 + k, y - r - 5 - k), (x + k, y - r + 4)])
    pygame.draw.line(surf, (236, 96, 96), (x - r // 2, y - r + 1), (x + r // 2, y - r + 1), 3)


class Rock:
    def __init__(self, f, tx, ty):
        self.owner, self.sx, self.sy = f, f.x, f.y
        self.x, self.y = f.x, f.y      # current spot (tail swipes swat projectiles by position)
        self.tx = max(ARENA_RECT.left + 20, min(ARENA_RECT.right - 20, tx))
        self.ty = max(ARENA_RECT.top + 20, min(ARENA_RECT.bottom - 20, ty))
        self.t, self.dur, self.alive, self.R = 0.0, random.uniform(0.6, 0.85), True, 32

    def update(self, dt, enemies, world):
        self.t += dt
        if self.t < self.dur:
            u = self.t / self.dur
            self.x, self.y = self.sx + (self.tx - self.sx) * u, self.sy + (self.ty - self.sy) * u - math.sin(u * math.pi) * 95
            return
        self.alive = False
        SFX_HIT.play()
        world["effects"].append(Shock(self.tx, self.ty, self.R + 10, (200, 190, 180), 0.25))
        for _ in range(5):
            world["particles"].append(Particle(self.tx, self.ty, (150, 142, 140), 150))
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.tx, e.y - self.ty) < self.R + e.radius * 0.7:
                e.receive_damage(10.0 * self.owner.dmg_mult, self.owner, world)

    def draw(self, surf):
        u = min(1.0, self.t / self.dur)
        pygame.draw.circle(surf, (226, 96, 90), (int(self.tx), int(self.ty)), self.R, 2)
        x, y = self.sx + (self.tx - self.sx) * u, self.sy + (self.ty - self.sy) * u - math.sin(u * math.pi) * 95
        pts = [(x + math.cos(u * 9 + k * 1.05) * (11 if k % 2 else 14), y + math.sin(u * 9 + k * 1.05) * (11 if k % 2 else 14)) for k in range(6)]
        pygame.draw.polygon(surf, (158, 150, 150), pts)
        pygame.draw.polygon(surf, (72, 64, 72), pts, 2)


class Gob(SquadMember):
    def __init__(self, i, x, y):
        super().__init__(TYPES[i], x, y, 100 / HP_MULT, GOB, 21, 235.0)
        self.dash = 0.0

    def update(self, dt, enemies, world):
        self.dash = max(0.0, self.dash - dt)
        self.dmg_taken_mult = 0.7 if self.dash > 0 else 1.0
        base = self.base_speed
        if self.dash > 0:
            self.base_speed = base * 1.6
        super().update(dt, enemies, world)
        self.base_speed = base

    def draw(self, surf, enemies):
        super().draw(surf, enemies)
        if self.alive and self.dash > 0:
            draw_sack(surf, self.x + 15, self.y - 15, 1.0)


class GoblinTeam(SquadTeam):
    MOVES, CD = ("rob", "gang", "rocks"), 1.8

    def make(self, i, x, y):
        return Gob(i, x, y)

    def update(self, dt, enemies, world):
        down = sum(not f.alive for f in self.fighters)
        for _ in range(down - getattr(self, "down", 0)):     # one falls: a random survivor gets 25 HP
            left = [f for f in self.fighters if f.alive]
            if left:
                f = random.choice(left)
                f.hp = min(f.max_hp, f.hp + 25)
                world["popups"].append(FloatingPopup(f.x, f.y - 36, "+25", HP_GREEN, WHITE, 24, 1.0))
                SFX_HEAL.play()
        self.down = down
        super().update(dt, enemies, world)

    def step_rob(self, dt, crew, tgt, living, world):
        if "who" not in self.m:
            self.m["who"] = sorted(crew, key=lambda f: math.hypot(f.x - tgt.x, f.y - tgt.y))[:2]
            self.m["done"] = set()
            SFX_WHOOSH.play()
        for f in crew:
            if f not in self.m["who"] or f in self.m["done"]:
                f.move_and_bounce(dt)
                continue
            f.go(tgt.x, tgt.y, 500, dt)
            if math.hypot(tgt.x - f.x, tgt.y - f.y) < f.radius + tgt.radius + 6 and not tgt.in_air:
                self.m["done"].add(f)
                if tgt.receive_damage(9.0 * f.dmg_mult, f, world):
                    take = min(9.0, tgt.team_ref.meter) if tgt.team_ref else 0.0
                    if take:
                        tgt.team_ref.meter -= take
                    self.meter = min(METER_MAX, getattr(self, "meter", 0.0) + take)
                    SFX_COIN.play()
                    world["popups"].append(FloatingPopup(f.x, f.y - 46, "STOLEN!", (240, 176, 50), WHITE, 17, 0.8))
                f.dash = 1.4
                a = math.atan2(f.y - tgt.y, f.x - tgt.x) + random.uniform(-0.7, 0.7)
                f.vx, f.vy = math.cos(a) * f.base_speed, math.sin(a) * f.base_speed
        return self.t > 1.5 or all(f in self.m["done"] or not f.free() for f in self.m["who"])

    def step_gang(self, dt, crew, tgt, living, world):
        n = len(crew)
        near = 0
        for i, f in enumerate(crew):
            a = i * math.tau / n + self.t * 2
            r = tgt.radius + f.radius - 7
            if f.go(tgt.x + math.cos(a) * r, tgt.y + math.sin(a) * r, 560, dt) < 14:
                near += 1
                f.hop = abs(math.sin(self.t * 16 + i)) * 8
        if near:
            tgt.cd_slow_timer = 0.15
            tgt.daze_timer = max(tgt.daze_timer, 0.15)
            self.m["bite"] = self.m.get("bite", 0.2) - dt * near / 4
            self.m["on"] = self.m.get("on", 0) + dt
            if self.m["bite"] <= 0:
                self.m["bite"] = 0.14
                f = random.choice(crew)
                tgt.receive_damage(4.0 * f.dmg_mult, f, world)
        return self.t > 2.2 or self.m.get("on", 0) > 1.15

    def step_rocks(self, dt, crew, tgt, living, world):
        k = self.m.setdefault("k", 0)
        for f in crew:
            f.move_and_bounce(dt, speed_override=90)
        if k < len(crew) and self.t > 0.25 + k * 0.17:
            f = crew[k]
            f.squash = 0.2
            world["projectiles"].append(Rock(f, tgt.x + tgt.vx * 0.45 + random.uniform(-26, 26), tgt.y + tgt.vy * 0.45 + random.uniform(-26, 26)))
            SFX_JUMP.play()
            self.m["k"] = k + 1
        return self.t > 1.1


for _i, _t in enumerate(TYPES):
    register_sprite(_t, GOB, image=[f"goblin_{_i + 1}", "goblin", "goblins"], name="Goblin", token="G")
register_roster("GOBLIN", [("Goblins", GOB)], GoblinTeam, portraits=TYPES)
