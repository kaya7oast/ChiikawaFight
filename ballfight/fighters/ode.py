"""
Ode (400 HP, 2.1s attack bar, 3-move cycle) - big, slow and gentle, until you upset him
- THUMP: one heavy stomp. The shockwave only hurts where the ring is (18 dmg), and it is slow enough to miss.
- ROLL: tucks in and rolls for 1.7s, bouncing off walls: 13 dmg and a big shove per hit.
- BOULDER: throws a huge rock at a marked spot (23 dmg, wide). It breaks into 5 smaller rocks that fly out
  in all directions, 10 dmg each.
- Passive GENTLE GIANT: takes only 35% knockback. Each quarter of his HP lost makes him more upset: +12% damage.
Picture: ode.png
"""
import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from ..drawing import *
from ..juice import Shock, HitSpark
from ..fonts import get_font
from ..teams import register_solo
from .base import BaseFighter

MOSS = (206, 188, 92)


class QuakeRing:
    def __init__(self, owner, x, y, dmg, reach=310):
        self.owner, self.x, self.y, self.dmg, self.reach = owner, x, y, dmg, reach
        self.r, self.alive, self.hit = 20.0, True, set()

    def update(self, dt, enemies, world):
        self.r += 330 * dt
        if self.r > self.reach:
            self.alive = False
        for e in enemies:
            d = math.hypot(e.x - self.x, e.y - self.y) or 1
            if e.alive and not e.in_air and e not in self.hit and abs(d - self.r) < e.radius * 0.8 + 6:
                self.hit.add(e)
                e.receive_damage(self.dmg, self.owner, world)
                e.apply_knockback((e.x - self.x) / d * 520, (e.y - self.y) / d * 520, self.owner)
        for _ in range(2):
            a = random.uniform(0, math.tau)
            p = (self.x + math.cos(a) * self.r, self.y + math.sin(a) * self.r)
            if ARENA_RECT.collidepoint(p):
                world["particles"].append(Particle(*p, (190, 170, 146), 60))

    def draw(self, surf):
        clip = surf.get_clip()
        surf.set_clip(ARENA_RECT)
        k = 1 - self.r / self.reach
        c = (int(self.x), int(self.y))
        pygame.draw.circle(surf, (128, 104, 86), c, int(self.r) + 5, max(3, int(15 * k) + 3))
        pygame.draw.circle(surf, (232, 214, 186), c, int(self.r) + 1, max(2, int(8 * k) + 1))
        surf.set_clip(clip)


def draw_rock(surf, x, y, r, shape, rot):
    pts = [(x + math.cos(rot + i * 0.698) * r * s, y + math.sin(rot + i * 0.698) * r * s) for i, s in enumerate(shape)]
    pygame.draw.polygon(surf, (162, 150, 144), pts)
    pygame.draw.polygon(surf, (196, 186, 178), [(px * 0.55 + (x - 6) * 0.45, py * 0.55 + (y - 8) * 0.45) for px, py in pts])
    pygame.draw.polygon(surf, (78, 66, 70), pts, 3)


class Boulder:
    def __init__(self, owner, tx, ty, dmg, split=False):
        self.split = split
        self.owner, self.sx, self.sy, self.dmg = owner, owner.x, owner.y, dmg
        self.x, self.y = owner.x, owner.y
        self.tx = max(ARENA_RECT.left + 40, min(ARENA_RECT.right - 40, tx))
        self.ty = max(ARENA_RECT.top + 40, min(ARENA_RECT.bottom - 40, ty))
        self.t, self.dur, self.alive, self.R = 0.0, 0.85, True, 78
        self.shape = [random.uniform(0.82, 1.1) for _ in range(9)]

    def update(self, dt, enemies, world):
        self.t += dt
        if self.t < self.dur:
            u = self.t / self.dur
            self.x, self.y = self.sx + (self.tx - self.sx) * u, self.sy + (self.ty - self.sy) * u - math.sin(u * math.pi) * 170
            return
        self.alive = False
        SFX_BOOM.play()
        world["shake"] = max(world["shake"], 9)
        world["effects"].append(Shock(self.tx, self.ty, self.R + 30, (214, 196, 168)))
        world["effects_top"].append(HitSpark(self.tx, self.ty, 220, "yellow", 0.38))
        for _ in range(12):
            world["particles"].append(Particle(self.tx, self.ty, (150, 138, 130), 260))
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.tx, e.y - self.ty) < self.R + e.radius * 0.6:
                e.receive_damage(self.dmg, self.owner, world)
                e.apply_daze(1.2)
        a = random.uniform(0, math.tau)
        for i in range(5 if self.split else 0):
            world["projectiles"].append(Shard(self.owner, self.tx, self.ty, a + i * math.tau / 5, 10 * self.owner.dmg_mult))

    def draw(self, surf):
        u = min(1.0, self.t / self.dur)
        pygame.draw.circle(surf, (226, 96, 90), (int(self.tx), int(self.ty)), self.R, 3)
        pygame.draw.circle(surf, (226, 150, 130), (int(self.tx), int(self.ty)), max(2, int(self.R * u)), 1)
        z = math.sin(u * math.pi)
        x, y, r = self.sx + (self.tx - self.sx) * u, self.sy + (self.ty - self.sy) * u - z * 170, 27 + z * 9
        draw_rock(surf, x, y, r, self.shape, u * 6)


class Shard:
    """A piece of the broken boulder. Flies straight, bounces off walls, breaks on the first foe."""
    def __init__(self, owner, x, y, ang, dmg):
        self.owner, self.dmg, self.t, self.alive = owner, dmg, 0.0, True
        self.vx, self.vy = math.cos(ang) * 400, math.sin(ang) * 400
        self.x = max(ARENA_RECT.left + 14, min(ARENA_RECT.right - 14, x + math.cos(ang) * 46))
        self.y = max(ARENA_RECT.top + 14, min(ARENA_RECT.bottom - 14, y + math.sin(ang) * 46))
        self.shape = [random.uniform(0.8, 1.15) for _ in range(9)]

    def update(self, dt, enemies, world):
        self.t += dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        if not ARENA_RECT.left + 12 < self.x < ARENA_RECT.right - 12:
            self.vx = math.copysign(self.vx, ARENA_RECT.centerx - self.x)
        if not ARENA_RECT.top + 12 < self.y < ARENA_RECT.bottom - 12:
            self.vy = math.copysign(self.vy, ARENA_RECT.centery - self.y)
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < e.radius + 12:
                e.receive_damage(self.dmg, self.owner, world)
                self.alive = False
                break
        if self.t > 1.0:
            self.alive = False
        if not self.alive:
            for _ in range(4):
                world["particles"].append(Particle(self.x, self.y, (150, 138, 130), 140))

    def draw(self, surf):
        draw_rock(surf, self.x, self.y, 14, self.shape, self.t * 9)


class OdeFighter(BaseFighter):
    def __init__(self, x, y):
        super().__init__("ODE", x, y, hp=400 / HP_MULT, color=MOSS, radius=41, speed=140.0)
        self.cd_max, self.cd_timer, self.idx = 2.1, 0.0, 0
        self.cds, self.dir, self.mood, self.roll, self.move = {}, (1.0, 0.0), 0, 0.0, None

    def apply_knockback(self, vx, vy, attacker=None, wall_damage=False, wall_daze=0.0):
        super().apply_knockback(vx * 0.35, vy * 0.35, attacker, wall_damage, wall_daze)

    def update(self, dt, enemies, world):
        if not self.alive or self.grabbed_by:
            return
        mood = min(3, int(4 * (1 - self.hp / self.max_hp)))
        if mood > self.mood:
            world["popups"].append(FloatingPopup(self.x, self.y - self.radius - 20, ("", "hmm.", "upset!", "ANGRY!!")[mood], (226, 110, 96), WHITE, 18 + mood * 4, 1.1))
        self.mood = max(mood, self.mood)
        self.dmg_mult = 1 + 0.12 * self.mood
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return
        self.check_enemy_food_pickup(world)
        living = [e for e in enemies if e.alive]
        near = min(living, key=lambda e: math.hypot(e.x - self.x, e.y - self.y)) if living else None
        if near is None:
            self.state = "ROAM"
        if self.state == "WINDUP":
            self.state_timer -= dt
            if self.state_timer <= 0:
                self.state = "ROAM"
                if self.move == "THUMP":
                    SFX_BOOM.play()
                    self.squash = 0.25
                    world["shake"] = max(world["shake"], 11)
                    world["hazards"].append(QuakeRing(self, self.x, self.y + self.radius * 0.4, 18 * self.dmg_mult))
                elif self.move == "BOULDER":
                    SFX_WHOOSH.play()
                    world["projectiles"].append(Boulder(self, near.x + near.vx * 0.4, near.y + near.vy * 0.4, 23 * self.dmg_mult, split=True))
                else:
                    a = math.atan2(near.y - self.y, near.x - self.x)
                    self.dir, self.cds = (math.cos(a), math.sin(a)), {}
                    self.state, self.state_timer = "ROLL", 1.7
                    SFX_SPIN.play()
            return
        if self.state == "ROLL":
            self.state_timer -= dt
            dx, dy = self.dir
            self.x += dx * 430 * dt
            self.y += dy * 430 * dt
            self.roll -= (1 if dx >= 0 else -1) * 620 * dt
            r = self.radius
            if self.x < ARENA_RECT.left + r or self.x > ARENA_RECT.right - r:
                dx = -dx
            if self.y < ARENA_RECT.top + r or self.y > ARENA_RECT.bottom - r:
                dy = -dy
            if (dx, dy) != self.dir:
                self.dir = (dx, dy)
                SFX_HEAVY.play()
                world["shake"] = max(world["shake"], 4)
            self.clamp_to_walls()
            for e in living:
                self.cds[e] = self.cds.get(e, 0) - dt
                d = math.hypot(e.x - self.x, e.y - self.y) or 1
                if self.cds[e] <= 0 and d < r + e.radius + 2 and not e.in_air:
                    self.cds[e] = 0.55
                    e.receive_damage(13 * self.dmg_mult, self, world)
                    e.apply_knockback((e.x - self.x) / d * 780, (e.y - self.y) / d * 780, self, wall_damage=True)
            if self.state_timer <= 0:
                self.state, self.roll = "ROAM", 0.0
            return
        self.move_and_bounce(dt)
        if living:
            self.cd_timer += dt * self.cd_rate()
            if self.cd_timer >= self.cd_max:
                self.cd_timer = 0.0
                self.move = ("BOULDER", "ROLL", "THUMP")[self.idx % 3]
                self.idx += 1
                self.state, self.state_timer = "WINDUP", 0.5
                SFX_WARN.play()

    def draw(self, surf, enemies):
        if not self.alive:
            return
        cx, cy = int(self.x), int(self.y)
        if self.state == "ROLL":
            for k in (3, 2, 1):
                pygame.draw.circle(surf, (206, 214, 200), (int(cx - self.dir[0] * k * 17), int(cy - self.dir[1] * k * 17)), int(self.radius * (1 - 0.16 * k)))
            POSE[2] = self.roll % 360
        elif self.state == "WINDUP":
            k = 1 - self.state_timer / 0.5
            if self.move == "THUMP":
                cy -= int(math.sin(k * math.pi) * 46)
            else:
                cx += int(math.sin(k * 40) * 4)
            draw_outlined_text(surf, get_font(26), "!", (240, 90, 80), WHITE, (cx, cy - self.radius - 20), 2)
        draw_ball_avatar(surf, self.type, cx, cy, self.radius)
        if self.stun_timer > 0:
            draw_dashed_circle(surf, MEDUSA_PURPLE, (cx, cy), self.radius + 6, 3, 16)


register_solo("ODE", "Ode", MOSS, OdeFighter, image="ode", token="O")
