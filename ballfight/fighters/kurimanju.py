"""
Kurimanju (250 HP, 2.0s attack cooldown, 3-move cycle) - drunken-master kit
- Passive TIPSY: every attack starts with a drink (+1 Tipsy, max 3). Each level: +10% damage, +8% speed and a
  wobblier walk. After attacking at Tipsy 3 he dozes off for 1.3s (takes 15% more damage), then wakes up sober with +20 HP.
- Passive LIQUID COURAGE: the 3rd drink rolls +10% attack or 15% less damage taken; it lasts until the next 3rd drink rerolls it.
- Attack 1 CAN TOSS: finishes the can and throws it. 15 dmg, bounces off 3 walls; where it lands or hits it leaves a
  big spill (5s). Foes who touch a spill SLIP: 4 dmg and they skid off spinning (wall slams hurt).
- Attack 2 DRUNKEN STAGGER: two sideways lurches (8 dmg body bump each) then a stick swing (16 dmg, big knockback,
  2s daze). Hard to predict, but it can miss.
- Attack 3 HAAAAH: one deep satisfied sigh, a cone in front of him: 15 dmg, pushes, 2s daze. Short range.
"""
import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from ..world_objects import *
from ..drawing import *
from ..fonts import get_font
from ..teams import register_solo
from .base import BaseFighter

KURI_BROWN = (176, 118, 70)
BEER_GOLD = (246, 196, 60)
INK = (74, 50, 40)
MAX_TIPSY, NAP_TIME = 3, 1.3
COURAGE = {"ATK": ("ATK +10%", (235, 90, 70)), "DEF": ("DEF +15%", (90, 150, 230))}
CONE_LEN, CONE_HALF = 220.0, 0.7


def draw_can(surf, cx, cy, rot=0.0, scale=1.0):
    w, h = int(17 * scale), int(26 * scale)
    c = pygame.Surface((w + 4, h + 4), pygame.SRCALPHA)
    pygame.draw.rect(c, (226, 232, 240), (2, 2, w, h), border_radius=5)
    pygame.draw.rect(c, BEER_GOLD, (2, 2 + h // 4, w, h // 2))
    pygame.draw.circle(c, (255, 250, 236), (2 + w // 2, 2 + h // 2), max(2, w // 4))
    pygame.draw.line(c, WHITE, (5, 5), (5, h - 3), 2)
    pygame.draw.rect(c, INK, (2, 2, w, h), 2, border_radius=5)
    if rot:
        c = pygame.transform.rotate(c, rot)
    surf.blit(c, c.get_rect(center=(int(cx), int(cy))))


def draw_stick(surf, cx, cy, angle, length=50, color=(140, 95, 55)):
    ex, ey = cx + math.cos(angle) * length, cy + math.sin(angle) * length
    pygame.draw.line(surf, (70, 45, 25), (cx, cy), (ex, ey), 8)
    pygame.draw.line(surf, color, (cx, cy), (ex, ey), 5)
    pygame.draw.circle(surf, color, (int(ex), int(ey)), 5)


class Spill:
    """Slippery puddle (world['floor'])."""
    RX, RY = 65, 35

    def __init__(self, x, y, owner):
        self.x = max(ARENA_RECT.left + 40, min(ARENA_RECT.right - 40, x))
        self.y = max(ARENA_RECT.top + 28, min(ARENA_RECT.bottom - 28, y))
        self.owner, self.life, self.t, self.alive, self.cd = owner, 5.0, 0.0, True, {}
        self.blobs = [(random.uniform(-0.85, 0.85), random.uniform(-0.7, 0.7), random.uniform(0.25, 0.5)) for _ in range(6)]

    def update(self, dt, enemies, world):
        self.life -= dt
        self.t += dt
        if self.life <= 0:
            self.alive = False
            return
        for e in enemies:
            self.cd[e] = self.cd.get(e, 0.0) - dt
            if not e.alive or e.in_air or e.grabbed_by or self.cd[e] > 0:
                continue
            if ((e.x - self.x) / (self.RX + e.radius * 0.5)) ** 2 + ((e.y - self.y) / (self.RY + e.radius * 0.5)) ** 2 <= 1:
                self.cd[e] = 1.6
                a = math.atan2(e.vy, e.vx) + random.uniform(-0.6, 0.6)
                e.receive_damage(4.0 * self.owner.dmg_mult, self.owner, world)
                e.apply_knockback(math.cos(a) * 820, math.sin(a) * 820, self.owner, wall_damage=True)
                e.slip = 0.7
                SFX_BOING.play()
                world["popups"].append(FloatingPopup(e.x, e.y - 52, "SLIP!", BEER_GOLD, WHITE, 20, 0.8))

    def draw(self, surf):
        k = min(1.0, self.t / 0.18) * min(1.0, self.life / 0.6)
        w, h = self.RX * k, self.RY * k
        if w < 4:
            return
        for col, g in (((196, 138, 36), 3), ((248, 206, 92), 0)):
            pygame.draw.ellipse(surf, col, (self.x - w - g, self.y - h - g, (w + g) * 2, (h + g) * 2))
            for bx, by, r in self.blobs:
                rr = r * w * 0.8 + g
                pygame.draw.ellipse(surf, col, (self.x + bx * w - rr, self.y + by * h - rr * 0.6, rr * 2, rr * 1.2))
        pygame.draw.ellipse(surf, (255, 236, 168), (self.x - w * 0.6, self.y - h * 0.62, w * 0.8, h * 0.5))
        for i in range(5):
            u = (self.t * 0.8 + i * 0.21) % 1
            pygame.draw.circle(surf, (255, 252, 236), (int(self.x + math.sin(i * 2.4) * w * 0.7), int(self.y + math.cos(i * 1.7) * h * 0.6 - u * 5)), max(1, int(4 * (1 - u))))


class CanProjectile:
    def __init__(self, x, y, angle, owner, bounces=3):
        self.x, self.y, self.owner, self.bounces = x, y, owner, bounces
        self.vx, self.vy = math.cos(angle) * 470, math.sin(angle) * 470
        self.radius, self.rot, self.alive, self.t = 14, 0.0, True, 0.0

    def update(self, dt, enemies, world):
        self.t += dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.rot += 780 * dt
        r, hit = self.radius, False
        if self.x < ARENA_RECT.left + r or self.x > ARENA_RECT.right - r:
            self.vx, hit = -self.vx, True
        if self.y < ARENA_RECT.top + r or self.y > ARENA_RECT.bottom - r:
            self.vy, hit = -self.vy, True
        self.x = max(ARENA_RECT.left + r, min(ARENA_RECT.right - r, self.x))
        self.y = max(ARENA_RECT.top + r, min(ARENA_RECT.bottom - r, self.y))
        if random.random() < dt * 30:
            world["particles"].append(Particle(self.x, self.y, BEER_GOLD, 60))
        if hit:
            SFX_BOUNCE.play()
            self.bounces -= 1
            if self.bounces <= 0:
                self.splat(world)
                return
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(self.x - e.x, self.y - e.y) <= r + e.radius:
                e.receive_damage(15.0 * self.owner.dmg_mult, self.owner, world)
                e.apply_knockback(self.vx * 0.8, self.vy * 0.8, self.owner)
                self.splat(world)
                return

    def splat(self, world):
        self.alive = False
        SFX_SPLASH.play()
        world["floor"].append(Spill(self.x, self.y, self.owner))
        for _ in range(8):
            world["particles"].append(Particle(self.x, self.y, BEER_GOLD, 170))

    def draw(self, surf):
        draw_can(surf, self.x, self.y, self.rot // 15 * 15, 1.1)


class BreathCone:
    """Warm sigh: soft puffs rolling outward (visual only)."""
    def __init__(self, x, y, ang):
        self.x, self.y, self.ang = x, y, ang
        self.life = self.max_life = 0.6
        self.p = [(random.uniform(-CONE_HALF, CONE_HALF), random.uniform(0.35, 1.0), random.uniform(10, 21)) for _ in range(20)]

    def update(self, dt):
        self.life -= dt

    def draw(self, surf):
        if self.life <= 0:
            return
        u = 1 - self.life / self.max_life
        k = 1 - (1 - u) ** 2
        for col, g in (((214, 156, 70), 2), ((255, 232, 168), 0), ((255, 250, 226), -6)):
            for a, d, r in self.p:
                q = r * (0.5 + 0.8 * k) * (1 - u ** 3) + g
                if q > 1:
                    x, y = self.x + math.cos(self.ang + a) * d * CONE_LEN * k, self.y + math.sin(self.ang + a) * d * CONE_LEN * k
                    pygame.draw.circle(surf, col, (int(x), int(y)), int(q))


class KurimanjuFighter(BaseFighter):
    BASE_SPEED = 205.0

    def __init__(self, x, y):
        super().__init__("KURIMANJU", x, y, hp=250, color=KURI_BROWN, radius=31, speed=self.BASE_SPEED)
        self.cd_max = 2.0
        self.cd_timer = 0.0
        self.attack_index = random.randrange(3)
        self.tipsy, self.sway, self.aim = 0, 0.0, 0.0
        self.courage = None          # None / "ATK" / "DEF"
        self.move, self.target = None, None
        self.steps, self.bumped, self.zig = 0, set(), 1
        self.dir = (0.0, 0.0)

    # ---- tipsy ----
    def drink(self, world):
        n = min(MAX_TIPSY, self.tipsy + 1)
        if n == MAX_TIPSY:
            self.courage = random.choice(("ATK", "DEF"))
            label, col = COURAGE[self.courage]
            world["popups"].append(FloatingPopup(self.x, self.y - 74, label, col, WHITE, 19, 1.3))
        self.set_tipsy(n)
        SFX_WEED.play()
        label = ("", "sip...", "tipsy~", "WASTED!")[self.tipsy]
        world["popups"].append(FloatingPopup(self.x, self.y - 50, label, BEER_GOLD, WHITE, 15 + self.tipsy * 3, 0.9))

    def set_tipsy(self, n):
        # speed is scaled up/down (not overwritten) so boss mode's slower walk is kept
        self.base_speed *= (1 + 0.08 * n) / (1 + 0.08 * self.tipsy)
        self.tipsy = n
        self.apply_buffs()

    def apply_buffs(self, napping=False):
        self.dmg_mult = (1.0 + 0.10 * self.tipsy) * (1.10 if self.courage == "ATK" else 1.0)
        self.dmg_taken_mult = (1.15 if napping else 1.0) * (0.85 if self.courage == "DEF" else 1.0)

    def end_move(self, world):
        if self.tipsy >= MAX_TIPSY:
            self.state, self.state_timer = "NAP", NAP_TIME
            self.apply_buffs(napping=True)
            world["popups"].append(FloatingPopup(self.x, self.y - 50, "zzz...", (150, 170, 230), WHITE, 22, 1.2))
        else:
            self.state = "ROAM"

    # ---- attacks ----
    def lurch(self, tgt):
        """Next zigzag step: towards the target but well off to one side."""
        a = math.atan2(tgt.y - self.y, tgt.x - self.x) + self.zig * random.uniform(0.32, 0.62)
        self.zig = -self.zig
        self.dir = (math.cos(a), math.sin(a))
        self.state, self.state_timer = "LURCH", 0.27
        self.bumped = set()
        self.squash = 0.16
        SFX_JUMP.play()

    def update(self, dt, enemies, world):
        if not self.alive or self.grabbed_by:
            return
        self.sway += dt * (3.2 + self.tipsy)
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return
        self.check_enemy_food_pickup(world)
        living = [e for e in enemies if e.alive]
        nearest = min(living, key=lambda e: math.hypot(e.x - self.x, e.y - self.y)) if living else None
        tgt = self.target if self.target and self.target.alive else nearest

        if self.state == "NAP":
            self.state_timer -= dt
            if self.state_timer <= 0:
                self.set_tipsy(0)
                self.hp = min(self.max_hp, self.hp + 20)
                self.state = "ROAM"
                world["popups"].append(FloatingPopup(self.x, self.y - 50, "+20 refreshed!", HP_GREEN, WHITE, 18, 0.8))
            return
        if self.state != "ROAM" and tgt is None:
            self.state = "ROAM"
        if self.state == "DRINK":
            self.state_timer -= dt
            self.aim = math.atan2(tgt.y - self.y, tgt.x - self.x)
            if self.state_timer <= 0:
                if self.move == "CAN":
                    SFX_WHOOSH.play()
                    # tipsier = more cans (1, 1, 2) and worse aim
                    for i in range(2 if self.tipsy >= MAX_TIPSY else 1):
                        off = random.uniform(-0.09, 0.09) * self.tipsy + i * 0.5
                        world["projectiles"].append(CanProjectile(self.x, self.y, self.aim + off, self))
                    self.end_move(world)
                elif self.move == "STAGGER":
                    self.steps = 2
                    self.zig = random.choice((-1, 1))
                    self.lurch(tgt)
                else:
                    self.state, self.state_timer = "INHALE", 0.42
            return
        if self.state == "INHALE":
            self.state_timer -= dt
            if self.state_timer <= 0:
                self.sigh(living, world)
            return
        if self.state == "LURCH":
            self.state_timer -= dt
            self.x += self.dir[0] * 520 * dt
            self.y += self.dir[1] * 520 * dt
            self.clamp_to_walls()
            for e in living:
                if e not in self.bumped and math.hypot(e.x - self.x, e.y - self.y) < self.radius + e.radius + 4:
                    self.bumped.add(e)
                    e.receive_damage(8.0 * self.dmg_mult, self, world)
                    e.apply_knockback(self.dir[0] * 420, self.dir[1] * 420, self)
            if self.state_timer <= 0:
                self.steps -= 1
                if self.steps > 0:
                    self.lurch(tgt)
                else:
                    self.state, self.state_timer = "SWING_IN", 0.24
                    a = math.atan2(tgt.y - self.y, tgt.x - self.x)
                    self.dir = (math.cos(a), math.sin(a))
                    self.weapon_angle = a - 1.7
            return
        if self.state == "SWING_IN":
            self.state_timer -= dt
            a = math.atan2(tgt.y - self.y, tgt.x - self.x)     # last step homes in
            self.dir = (math.cos(a), math.sin(a))
            self.x += self.dir[0] * 430 * dt
            self.y += self.dir[1] * 430 * dt
            self.clamp_to_walls()
            if self.state_timer <= 0:
                self.state, self.state_timer = "SWING", 0.26
                SFX_SPIN.play()
                for e in living:
                    d = math.hypot(e.x - self.x, e.y - self.y) or 1
                    if d <= self.radius + e.radius + 60:
                        e.receive_damage(16.0 * self.dmg_mult, self, world)
                        e.apply_daze(2.0)
                        e.apply_knockback((e.x - self.x) / d * 1150, (e.y - self.y) / d * 1150, self, wall_damage=True)
            return
        if self.state == "SWING":
            self.state_timer -= dt
            self.weapon_angle += 13 * dt
            if self.state_timer <= 0:
                self.end_move(world)
            return

        # drunk walk: the more tipsy, the more his heading swings about
        if self.tipsy:
            turn = math.sin(self.sway * 1.7) * 1.5 * self.tipsy * dt
            c, s = math.cos(turn), math.sin(turn)
            self.vx, self.vy = self.vx * c - self.vy * s, self.vx * s + self.vy * c
        self.move_and_bounce(dt)
        if living:
            self.cd_timer += dt * self.cd_rate()
            if self.cd_timer >= self.cd_max:
                self.cd_timer = 0.0
                self.move = ("CAN", "STAGGER", "SIGH")[self.attack_index]
                # the sigh is short range: swap it for a can if nobody is close
                if self.move == "SIGH" and math.hypot(nearest.x - self.x, nearest.y - self.y) > CONE_LEN + 40:
                    self.move = "CAN"
                self.attack_index = (self.attack_index + 1) % 3
                self.target = nearest
                self.state, self.state_timer = "DRINK", 0.42
                self.drink(world)

    def sigh(self, living, world):
        SFX_WHOOSH.play()
        world["effects"].append(BreathCone(self.x, self.y, self.aim))
        world["popups"].append(FloatingPopup(self.x, self.y - 54, "HAAAAH~", BEER_GOLD, WHITE, 22, 1.0))
        for e in living:
            d = math.hypot(e.x - self.x, e.y - self.y) or 1
            off = abs((math.atan2(e.y - self.y, e.x - self.x) - self.aim + math.pi) % math.tau - math.pi)
            if d <= CONE_LEN + e.radius and (off < CONE_HALF or d < self.radius + e.radius + 10):
                e.receive_damage(15.0 * self.dmg_mult, self, world)
                e.apply_daze(2.0)
                e.apply_knockback((e.x - self.x) / d * 760, (e.y - self.y) / d * 760, self)
        self.end_move(world)

    # ---- picture ----
    def draw(self, surf, enemies):
        if not self.alive:
            return
        cx, cy = int(self.x), int(self.y)
        st = self.state
        nap = st == "NAP"
        if self.tipsy or nap:
            POSE[2] = 78 if nap else math.sin(self.sway * 2) * 7 * self.tipsy
        if st in ("SWING_IN", "SWING"):
            draw_stick(surf, cx, cy, self.weapon_angle, 68)
        elif st == "LURCH":
            for k in (3, 2, 1):   # afterimage smear
                pygame.draw.circle(surf, (255, 232, 176), (int(cx - self.dir[0] * k * 17), int(cy - self.dir[1] * k * 17)), int(self.radius * (1 - k * 0.2)))
        elif not nap:
            draw_stick(surf, cx, cy, self.weapon_angle * 0.3 + 0.6, 40)
        if st == "INHALE":
            k = 1 - self.state_timer / 0.42
            POSE[0] = POSE[1] = 1 + 0.2 * k
            for i in range(7):    # air being sucked in shows where the sigh is aimed
                u = (k * 1.6 + i * 0.143) % 1
                a = self.aim + math.sin(i * 2.1) * CONE_HALF
                d = CONE_LEN * (1 - u)
                pygame.draw.circle(surf, (255, 226, 150), (int(cx + math.cos(a) * d), int(cy + math.sin(a) * d)), 4)
        draw_ball_avatar(surf, self.type, cx, cy, self.radius)
        if st == "DRINK":
            k = 1 - max(0.0, self.state_timer) / 0.42
            draw_can(surf, cx + 20, cy - 14 - 8 * k, 20 + 100 * k, 1.15)
        if nap:
            for i in range(3):
                u = (self.sway * 0.12 + i * 0.33) % 1
                t = get_font(int(12 + 12 * u)).render("z", True, (110, 130, 200))
                surf.blit(t, (cx + 16 + u * 22, cy - 26 - u * 34))
        for i in range(MAX_TIPSY):  # tipsy pips under him
            p = (cx - 14 + i * 14, cy + self.radius + 13)
            pygame.draw.circle(surf, INK, p, 6)
            pygame.draw.circle(surf, BEER_GOLD if i < self.tipsy else (226, 218, 210), p, 4)
        if self.courage:
            label, col = COURAGE[self.courage]
            t = get_font(11).render(label, True, WHITE)
            r = t.get_rect(center=(cx, cy + self.radius + 28)).inflate(8, 2)
            pygame.draw.rect(surf, col, r, border_radius=6)
            surf.blit(t, t.get_rect(center=r.center))
        if self.stun_timer > 0:
            draw_dashed_circle(surf, MEDUSA_PURPLE, (cx, cy), self.radius + 6, 3, 16)


register_solo("KURIMANJU", "Kurimanju", KURI_BROWN, KurimanjuFighter, image=["kurimanju", "kuromanju"])
