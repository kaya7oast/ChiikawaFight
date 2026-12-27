"""
The Witch (350 HP, 2.3s attack bar, 5-move cycle) - body-swap trickery
- DOLL SWAP: throws a doll. If it hits (8 dmg) she and the victim trade places AND looks for 4s. While swapped,
  45% of the damage aimed at her lands on the victim instead.
- HEX: three slow homing orbs, 7 dmg each, and each one knocks the victim's attack bar back a bit.
- MAD DASH: she sprints at the foe cackling: 14.4 dmg and a big shove. Two tries.
- TOY CURSE: chants while a magic circle closes around a foe (it can still walk out). Caught = 14 dmg and stuck inside a
  plastic toy for 1.3s. In the story she traps souls in little toy figures like this.
- BODY DEALER: three little dolls climb out of her sleeve and toddle after the foes: 9 dmg each and a slowed attack bar.
- SUPER: see Effigy below.
Picture: witch.png
"""
import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from ..drawing import *
from ..assets import get_avatar
from ..fonts import get_font
from ..juice import Shock, HitSpark
from ..teams import register_solo
from .base import BaseFighter

HEXG = (138, 160, 88)
PURPLE = (164, 104, 206)
SWAP_TIME = 4.0


def draw_doll(surf, x, y, s=1.0, rot=0.0):
    """Little sackcloth doll with button eyes."""
    q = int(60 * s)
    d = pygame.Surface((q, q), pygame.SRCALPHA)
    c, r = q // 2, q // 5
    cloth, ink = (214, 186, 146), (92, 66, 58)
    for a, b in (((c, c), (c - r * 1.7, c + r * 0.3)), ((c, c), (c + r * 1.7, c + r * 0.3)), ((c, c + r), (c - r * 0.8, c + r * 2.2)), ((c, c + r), (c + r * 0.8, c + r * 2.2))):
        pygame.draw.line(d, ink, a, b, max(4, r // 2 + 4))
        pygame.draw.line(d, cloth, a, b, max(2, r // 2))
    pygame.draw.ellipse(d, ink, (c - r - 2, c - 2, r * 2 + 4, r * 2 + 4))
    pygame.draw.ellipse(d, cloth, (c - r, c, r * 2, r * 2))
    pygame.draw.circle(d, ink, (c, c - r + 1), r + 3)
    pygame.draw.circle(d, cloth, (c, c - r + 1), r + 1)
    for k in (-1, 1):
        pygame.draw.circle(d, PURPLE, (int(c + k * r * 0.45), c - r), max(2, r // 4))
    pygame.draw.line(d, ink, (c - r * 0.4, c - r * 0.45), (c + r * 0.4, c - r * 0.45), 2)
    if rot:
        d = pygame.transform.rotate(d, rot)
    surf.blit(d, d.get_rect(center=(int(x), int(y))))


class DollShot:
    def __init__(self, owner, ang):
        self.owner, self.x, self.y, self.t, self.alive = owner, owner.x, owner.y, 0.0, True
        self.vx, self.vy, self.bounces = math.cos(ang) * 430, math.sin(ang) * 430, 2

    def update(self, dt, enemies, world):
        self.t += dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        hit = False
        if self.x < ARENA_RECT.left + 14 or self.x > ARENA_RECT.right - 14:
            self.vx, hit = -self.vx, True
        if self.y < ARENA_RECT.top + 14 or self.y > ARENA_RECT.bottom - 14:
            self.vy, hit = -self.vy, True
        self.x = max(ARENA_RECT.left + 14, min(ARENA_RECT.right - 14, self.x))
        self.y = max(ARENA_RECT.top + 14, min(ARENA_RECT.bottom - 14, self.y))
        if hit:
            self.bounces -= 1
            self.alive = self.bounces >= 0
        for e in enemies:
            if self.alive and e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < e.radius + 16:
                self.alive = False
                if e.receive_damage(8.0 * self.owner.dmg_mult, self.owner, world) and e.alive:
                    self.owner.swap_with(e, world)

    def draw(self, surf):
        for k in range(1, 4):
            pygame.draw.circle(surf, PURPLE, (int(self.x - self.vx * 0.03 * k), int(self.y - self.vy * 0.03 * k)), 9 - k * 2)
        draw_doll(surf, self.x, self.y, 0.85, self.t * 500 // 15 * 15)


class HexOrb:
    def __init__(self, owner, target, ang):
        self.owner, self.target, self.a = owner, target, ang
        self.x, self.y, self.vx, self.vy, self.t, self.alive = owner.x, owner.y, 0.0, 0.0, 0.0, True

    def update(self, dt, enemies, world):
        self.t += dt
        if self.t > 3.0:
            self.alive = False
            return
        if self.target.alive:
            want = math.atan2(self.target.y - self.y, self.target.x - self.x)
            self.a += max(-3 * dt, min(3 * dt, (want - self.a + math.pi) % math.tau - math.pi))
        sp = 170 + self.t * 80
        self.x += (math.cos(self.a) * sp + self.vx) * dt
        self.y += (math.sin(self.a) * sp + self.vy) * dt
        self.x = max(ARENA_RECT.left + 9, min(ARENA_RECT.right - 9, self.x))
        self.y = max(ARENA_RECT.top + 9, min(ARENA_RECT.bottom - 9, self.y))
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < e.radius + 11:
                self.alive = False
                if e.receive_damage(7.0 * self.owner.dmg_mult, self.owner, world):
                    bar = e if hasattr(e, "cd_timer") else e.team_ref
                    if bar is not None and hasattr(bar, "cd_timer"):
                        bar.cd_timer = max(0.0, bar.cd_timer - 0.3)
                    world["popups"].append(FloatingPopup(e.x, e.y - 50, "HEXED", PURPLE, WHITE, 15, 0.7))
                return

    def draw(self, surf):
        x, y = int(self.x), int(self.y)
        for k in range(4):
            a = self.t * 7 + k * math.tau / 4
            pygame.draw.circle(surf, HEXG, (int(x + math.cos(a) * 14), int(y + math.sin(a) * 14)), 4)
        pygame.draw.circle(surf, (74, 44, 96), (x, y), 12)
        pygame.draw.circle(surf, PURPLE, (x, y), 9)
        pygame.draw.circle(surf, (236, 214, 255), (x - 3, y - 3), 3)


class ToyCurse:
    """A circle that creeps after one foe, then snaps shut. Whoever is inside becomes a toy for a moment."""
    CLOSE, R, HOLD = 1.0, 66, 1.3

    def __init__(self, owner, target):
        self.owner, self.target = owner, getattr(target, "foe", target)
        self.x, self.y, self.t, self.alive = self.target.x, self.target.y, 0.0, True

    def update(self, dt, enemies, world):
        self.t += dt
        if not self.owner.alive:
            self.alive = False
            return
        e = self.target
        if e.alive:                                    # follows, but slower than most fighters run
            d = math.hypot(e.x - self.x, e.y - self.y)
            if d > 1:
                s = min(d, 125 * dt)
                self.x += (e.x - self.x) / d * s
                self.y += (e.y - self.y) / d * s
        if self.t < self.CLOSE:
            return
        self.alive = False
        world["effects"].append(Shock(self.x, self.y, self.R + 14, PURPLE, 0.35))
        SFX_SUPER.play()
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < self.R + e.radius * 0.4:
                if e.receive_damage(14.0 * self.owner.dmg_mult, self.owner, world) and e.alive and "update" not in e.__dict__:
                    e.apply_stun(self.HOLD, world)
                    if e.stun_timer > 0:
                        world["effects_top"].append(ToyBox(e, self.HOLD))

    def draw(self, surf):
        k = min(1.0, self.t / self.CLOSE)
        x, y = int(self.x), int(self.y)
        pygame.draw.circle(surf, PURPLE, (x, y), self.R, 3)
        pygame.draw.circle(surf, HEXG, (x, y), int(self.R * (1.75 - 0.75 * k)), 3)
        pts = [(x + math.cos(self.t * 2.4 + i * math.tau * 2 / 5) * self.R, y + math.sin(self.t * 2.4 + i * math.tau * 2 / 5) * self.R) for i in range(5)]
        pygame.draw.polygon(surf, PURPLE, pts, 2)


class ToyBox:
    """The clear plastic box a cursed fighter is stuck in."""
    def __init__(self, f, time):
        self.f, self.life = f, time

    def update(self, dt):
        self.life -= dt
        if not self.f.alive or self.f.stun_timer <= 0:
            self.life = 0.0

    def draw(self, surf):
        f = self.f
        if self.life <= 0 or f.in_air or f.hidden:
            return
        r = f.radius
        w, h = int(r * 2.5), int(r * 2.8)
        b = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(b, (214, 232, 255, 70), b.get_rect(), border_radius=8)
        pygame.draw.rect(b, (120, 104, 150), b.get_rect(), 3, border_radius=8)
        pygame.draw.rect(b, (196, 150, 226), (0, h - 13, w, 13), border_bottom_left_radius=8, border_bottom_right_radius=8)
        pygame.draw.rect(b, (120, 104, 150), (0, h - 13, w, 13), 3, border_bottom_left_radius=8, border_bottom_right_radius=8)
        pygame.draw.line(b, (255, 255, 255, 190), (9, 26), (24, 9), 4)
        pygame.draw.line(b, (255, 255, 255, 150), (9, 40), (34, 13), 3)
        wob = math.sin(self.life * 40) * (3 if self.life < 0.35 else 0)      # rattles just before it pops
        surf.blit(b, b.get_rect(center=(int(f.x + wob), int(f.y))))


class Toddler:
    """A sackcloth doll that waddles after a foe."""
    def __init__(self, owner, target, ang):
        self.owner, self.target = owner, target
        self.x, self.y, self.t, self.alive = owner.x + math.cos(ang) * 34, owner.y + math.sin(ang) * 34, 0.0, True
        self.vx, self.vy = math.cos(ang) * 200, math.sin(ang) * 200

    def update(self, dt, enemies, world):
        self.t += dt
        if self.t > 5.0 or not self.owner.alive:
            self.alive = False
            world["effects"].append(Shock(self.x, self.y, 30, (214, 186, 146), 0.25))
            return
        if not self.target.alive:
            live = [e for e in enemies if e.alive]
            if not live:
                return
            self.target = min(live, key=lambda e: math.hypot(e.x - self.x, e.y - self.y))
        if self.t > 0.35:
            a = math.atan2(self.target.y - self.y, self.target.x - self.x)
            k = min(1.0, dt * 5)
            self.vx += (math.cos(a) * 185 - self.vx) * k
            self.vy += (math.sin(a) * 185 - self.vy) * k
        self.x = max(ARENA_RECT.left + 14, min(ARENA_RECT.right - 14, self.x + self.vx * dt))
        self.y = max(ARENA_RECT.top + 14, min(ARENA_RECT.bottom - 14, self.y + self.vy * dt))
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < e.radius + 13:
                self.alive = False
                if e.receive_damage(9.0 * self.owner.dmg_mult, self.owner, world):
                    bar = e if hasattr(e, "cd_timer") else e.team_ref
                    if bar is not None and hasattr(bar, "cd_timer"):
                        bar.cd_timer = max(0.0, bar.cd_timer - 0.25)
                return

    def draw(self, surf):
        pygame.draw.ellipse(surf, (120, 104, 130), (self.x - 13, self.y + 13, 26, 8))
        draw_doll(surf, self.x, self.y - abs(math.sin(self.t * 9)) * 5, 0.72, int(math.sin(self.t * 9) * 3) * 5)


_GREY = {}


def grey_avatar(typ, d):
    key = (typ, int(d))
    if key not in _GREY:
        img = get_avatar(typ, d)
        if img is None:
            return None
        try:
            g = pygame.transform.grayscale(img)
        except AttributeError:              # older pygame: just wash the colour out
            g = img.copy()
            g.fill((60, 60, 60, 0), special_flags=pygame.BLEND_RGBA_ADD)
        g.fill((176, 172, 190, 255), special_flags=pygame.BLEND_RGBA_MULT)
        _GREY[key] = g
    return _GREY[key]


class Effigy(BaseFighter):
    """
    The Witch's super: a grey copy of one foe, stuck in the middle of the arena for 15s. Everyone can hit it (even
    the one it copies!) and 75% of whatever it takes goes to the real one. Nothing moves it. It steps out (clock paused) while Kani is
    using the middle to read, or for her super.
    """
    core = hud = False
    TIME, SHARE = 15.0, 0.75

    def __init__(self, owner, foe, x, y):
        super().__init__(foe.type, x, y, hp=1, color=(150, 146, 162), radius=max(32, foe.radius), speed=0.0)
        self.owner, self.foe, self.home = owner, foe, (float(x), float(y))
        self.left, self.away, self.t, self.team_ref = self.TIME, False, 0.0, foe.team_ref
        self.zap = 0.0
        self.vx = self.vy = 0.0

    @property
    def alive(self):
        return self.left > 0 and not self.away

    # nothing sticks to it
    def apply_knockback(self, *a, **k):
        pass

    def apply_stun(self, *a, **k):
        pass

    def apply_daze(self, *a, **k):
        pass

    def clamp_to_walls(self):
        return True              # so anything "thrown into a wall" lands straight away

    def receive_damage(self, amount, attacker, world):
        if not self.alive:
            return False
        self.squash = 0.22
        world["effects_top"].append(HitSpark(self.x, self.y, 100, "white", 0.28))
        for _ in range(5):
            world["particles"].append(Particle(self.x, self.y, PURPLE, 150))
        self.zap = 0.3
        if attacker is None or attacker.team_ref is self.foe.team_ref:
            attacker = self.owner        # they hit their own copy: the Witch gets the credit
        self.foe.receive_damage(amount * self.SHARE, attacker, world)
        return True

    def tick(self, dt, fighters, world):
        self.t += dt
        self.zap = max(0.0, self.zap - dt)
        self.squash = max(0.0, self.squash - dt)
        self.x, self.y = self.home
        self.vx = self.vy = 0.0
        self.grabbed_by = self.attached_by = None
        if not self.owner.alive:
            self.left = 0.0
            return
        if not self.foe.alive:                     # the real one is gone: copy a surviving teammate instead
            mates = [f for f in fighters if f.alive and f.core and f.side_key == self.foe.side_key]
            if not mates:
                self.left = 0.0
                return
            self.foe = min(mates, key=lambda f: f.hp)
            self.type, self.team_ref = self.foe.type, self.foe.team_ref
        self.type = self.foe.type
        sup = world.get("super")
        reading = any(f.type == "KANI" and f.alive and (f.state in ("READ_MOVE", "READING") or (sup and sup.owner is f)) for f in fighters)
        if reading != self.away:
            self.away = reading
            world["effects"].append(Shock(self.x, self.y, 70, PURPLE, 0.35))
            if reading:
                world["popups"].append(FloatingPopup(self.x, self.y - 50, "excuse me...", (170, 160, 190), WHITE, 15, 1.0))
        if self.away:
            return
        self.left -= dt
        if self.left <= 0:
            world["effects"].append(Shock(self.x, self.y, 80, (150, 146, 162), 0.4))
            return
        for f in fighters:                         # solid and immovable: balls bounce off it
            if not f.alive or f.in_air or f.grabbed_by or f.hidden or "update" in f.__dict__ or f.state not in f.COLLIDE_STATES:
                continue
            d = math.hypot(f.x - self.x, f.y - self.y)
            gap = self.radius + f.radius
            if 0 < d < gap:
                nx, ny = (f.x - self.x) / d, (f.y - self.y) / d
                f.x, f.y = self.x + nx * gap, self.y + ny * gap
                s = f.bounce_speed()
                f.vx, f.vy = nx * s, ny * s
                f.squash = max(f.squash, 0.12)

    def draw(self, surf, enemies=()):
        if not self.alive:
            return
        cx, cy = int(self.x), int(self.y)
        f = self.foe
        if f.alive:                                # thread to the real one, bright when damage travels along it
            pts = [(cx + (f.x - cx) * u / 14, cy + (f.y - cy) * u / 14 + math.sin(u * 1.2 + self.t * 6) * 5) for u in range(15)]
            pygame.draw.lines(surf, (226, 170, 255) if self.zap > 0 else (150, 120, 176), False, pts, 5 if self.zap > 0 else 2)
        rise = min(1.0, self.t / 0.5)
        r = self.radius
        pygame.draw.ellipse(surf, (70, 58, 86), (cx - r, cy + r * 0.62, r * 2, r * 0.6))
        img = grey_avatar(self.type, r * 2)
        if img is not None:
            q = math.sin(self.squash * 34) * self.squash * 1.4
            w, h = max(2, int(img.get_width() * (1 + q))), max(2, int(img.get_height() * rise * (1 - q)))
            img = pygame.transform.scale(img, (w, h))
            surf.blit(img, img.get_rect(midbottom=(cx, int(cy + r * 1.15))))
            for k in range(-2, 3):                 # stitches
                yy = cy + k * r * 0.26
                pygame.draw.line(surf, (92, 66, 112), (cx + r * 0.42, yy - 4), (cx + r * 0.62, yy + 4), 3)
                pygame.draw.line(surf, (92, 66, 112), (cx + r * 0.62, yy - 4), (cx + r * 0.42, yy + 4), 3)
        k = self.left / self.TIME                  # time left
        box = pygame.Rect(0, 0, r * 2 + 28, r * 2 + 28)
        box.center = (cx, cy)
        pygame.draw.arc(surf, PURPLE, box, math.pi / 2, math.pi / 2 + math.tau * k, 4)
        t = get_font(13).render(f"{math.ceil(self.left)}", True, WHITE)
        b = t.get_rect(center=(cx, cy + r + 20)).inflate(12, 4)
        pygame.draw.rect(surf, (104, 72, 132), b, border_radius=8)
        surf.blit(t, t.get_rect(center=b.center))


class WitchFighter(BaseFighter):
    def __init__(self, x, y):
        super().__init__("WITCH", x, y, hp=350 / HP_MULT, color=HEXG, radius=32, speed=220.0)
        self.cd_max, self.cd_timer, self.idx = 2.3, 0.0, 0
        self.victim, self.swap_t, self._sharing = None, 0.0, False
        self.move, self.tries, self.dir, self.hit, self.t = None, 0, (1.0, 0.0), set(), 0.0

    # ---- body swap ----
    def swap_with(self, e, world):
        e = getattr(e, "foe", e)       # hitting the grey copy swaps her with the real one
        self.unswap()
        if not e.alive or e.in_air:
            return
        if not self.grabbed_by and not e.grabbed_by and "update" not in e.__dict__:
            self.x, self.y, e.x, e.y = e.x, e.y, self.x, self.y
            self.clamp_to_walls()
            e.clamp_to_walls()
        self.victim, self.swap_t = e, SWAP_TIME
        self.look, e.look = e.type, self.type
        SFX_SUPER.play()
        for f in (self, e):
            f.squash = 0.25
            world["effects"].append(Shock(f.x, f.y, 70, PURPLE, 0.4))
            world["popups"].append(FloatingPopup(f.x, f.y - 52, "SWAPPED!", PURPLE, WHITE, 20, 1.0))

    def unswap(self):
        if self.victim is not None:
            self.victim.look = None
        self.victim, self.look, self.swap_t = None, None, 0.0

    def receive_damage(self, amount, attacker, world):
        v = self.victim
        if v is not None and v.alive and attacker is not None and not self._sharing and not v.in_air:
            self._sharing = True
            v.receive_damage(amount * 0.45, self, world)
            hit = super().receive_damage(amount * 0.55, attacker, world)
            self._sharing = False
        else:
            hit = super().receive_damage(amount, attacker, world)
        if not self.alive:
            self.unswap()
        return hit

    def update_status(self, dt, world):
        super().update_status(dt, world)
        if self.victim is not None:
            self.swap_t -= dt
            if self.swap_t <= 0 or not self.victim.alive or not self.alive:
                self.unswap()

    def rush(self, near):
        a = math.atan2(near.y - self.y, near.x - self.x)
        self.dir, self.hit = (math.cos(a), math.sin(a)), set()
        self.state, self.state_timer = "DASH", 0.5
        self.tries -= 1
        SFX_WHOOSH.play()

    def update(self, dt, enemies, world):
        if not self.alive or self.grabbed_by:
            return
        self.t += dt
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return
        self.check_enemy_food_pickup(world)
        living = [e for e in enemies if e.alive]
        near = min(living, key=lambda e: math.hypot(e.x - self.x, e.y - self.y)) if living else None
        if near is None:
            self.state = "ROAM"
        if self.state == "CAST":
            self.state_timer -= dt
            if self.state_timer <= 0:
                self.state = "ROAM"
                a = math.atan2(near.y + near.vy * 0.25 - self.y, near.x + near.vx * 0.25 - self.x)
                if self.move == "SWAP":
                    world["projectiles"].append(DollShot(self, a))
                    SFX_WHOOSH.play()
                elif self.move == "HEX":
                    for k in (-1, 0, 1):
                        world["projectiles"].append(HexOrb(self, random.choice(living), a + k * 0.9))
                    SFX_CHARGE.play()
                elif self.move == "CURSE":
                    world["hazards"].append(ToyCurse(self, near))
                    SFX_CHARGE.play()
                elif self.move == "DOLLS":
                    for k in (-1, 0, 1):
                        world["projectiles"].append(Toddler(self, random.choice(living), a + k * 1.1))
                    SFX_BOING.play()
                else:
                    self.tries = 2
                    self.rush(near)
            return
        if self.state == "DASH":
            self.state_timer -= dt
            a = math.atan2(near.y - self.y, near.x - self.x)
            cur = math.atan2(self.dir[1], self.dir[0])
            if not self.hit:
                cur += max(-1.6 * dt, min(1.6 * dt, (a - cur + math.pi) % math.tau - math.pi))
                self.dir = (math.cos(cur), math.sin(cur))
            self.x += self.dir[0] * 610 * dt
            self.y += self.dir[1] * 610 * dt
            self.clamp_to_walls()
            for e in living:
                if e not in self.hit and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < self.radius + e.radius + 5:
                    self.hit.add(e)
                    e.receive_damage(14.4 * self.dmg_mult, self, world)
                    e.apply_knockback(self.dir[0] * 880, self.dir[1] * 880, self, wall_damage=True)
            if self.state_timer <= 0:
                if self.tries > 0 and not self.hit:
                    self.rush(near)
                else:
                    self.state = "ROAM"
            return
        self.move_and_bounce(dt)
        if living:
            self.cd_timer += dt * self.cd_rate()
            if self.cd_timer >= self.cd_max:
                self.cd_timer = 0.0
                self.move = ("SWAP", "CURSE", "DASH", "DOLLS", "HEX")[self.idx % 5]
                self.idx += 1
                self.state, self.state_timer = "CAST", 0.45
                SFX_JUMP.play()

    def draw(self, surf, enemies):
        if not self.alive:
            return
        cx, cy = int(self.x), int(self.y)
        if self.victim is not None and self.victim.alive:      # thread between the swapped pair
            v = self.victim
            pts = [(self.x + (v.x - self.x) * u / 14, self.y + (v.y - self.y) * u / 14 + math.sin(u * 1.3 + self.t * 9) * 6) for u in range(15)]
            pygame.draw.lines(surf, PURPLE, False, pts, 3)
            for f in (self, v):
                pygame.draw.circle(surf, PURPLE, (int(f.x), int(f.y)), f.radius + 8, 3)
        if self.state == "CAST":
            for i in range(6):
                a = self.t * 8 + i * math.tau / 6
                pygame.draw.circle(surf, PURPLE if i % 2 else HEXG, (int(cx + math.cos(a) * (self.radius + 13)), int(cy + math.sin(a) * (self.radius + 13))), 5)
        elif self.state == "DASH":
            for k in range(1, 5):
                pygame.draw.circle(surf, (92, 78, 104), (int(cx - self.dir[0] * k * 19), int(cy - self.dir[1] * k * 19)), max(4, self.radius - k * 6))
            POSE[2] = math.sin(self.t * 34) * 9
        draw_ball_avatar(surf, self.type, cx, cy, self.radius)
        if self.stun_timer > 0:
            draw_dashed_circle(surf, MEDUSA_PURPLE, (cx, cy), self.radius + 6, 3, 16)


register_solo("WITCH", "The Witch", HEXG, WitchFighter, image=["witch", "majyo"], token="W")
