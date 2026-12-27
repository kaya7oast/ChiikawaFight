"""
Pajama Party (4 x 115 HP, one shared 2.1s attack bar) - a dance squad that attacks on the beat
(damage numbers below are before their flat +15%)
- CONGA LINE: single file straight through the target, 10 dmg per dancer.
- BROOM SPIN: all of them spin on the spot with a broom. 20 dmg per broom, +10 for every member already down
  (flat, the +15% and ENCORE do not apply).
- SING-ALONG: three beats of music notes, one from each dancer (6 dmg, gently homing).
- Passive ENCORE: for every member down, the others heal 15 and hit 17% harder.
- SUPER: 8 beats with all four, one beat less for every member down (their lanes get wider).
"""
import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from ..drawing import *
from ..registry import register_sprite, register_roster
from ..voices import play_voice, has_voice
from ..juice import Shock
from .squad import SquadMember, SquadTeam

COLS = [(126, 196, 118), (240, 128, 152), (172, 150, 226), (170, 180, 198)]
TYPES = ["PAJAMA_GREEN", "PAJAMA_PINK", "PAJAMA_PURPLE", "PAJAMA_WHITE"]
BEAT = 0.42


def draw_note(surf, x, y, col, s=1.0, rot=0.0):
    x, y = int(x), int(y)
    r = max(3, int(7 * s))
    tx, ty = x + r - 1 + math.sin(rot) * 5, y - int(24 * s)
    for c, w in (((62, 48, 80), 3), (col, 0)):
        pygame.draw.line(surf, c, (x + r - 1, y), (tx, ty), 3 + w)
        pygame.draw.line(surf, c, (tx, ty), (tx + 10 * s, ty + 9 * s), 4 + w)
        pygame.draw.circle(surf, c, (x, y), r + w // 2)


def sing(short=False):
    """sounds/pajama_song.(ogg/mp3/wav) if you have added one, otherwise the little tune written for this game.
    (The old pajama_party.ogg clip is Usagi's voice, so it is not used.)"""
    if has_voice("pajama_song"):
        play_voice("pajama_song", cooldown=3 if short else 0, maxtime=1500 if short else 6200)
    else:
        (SFX_PAJAMA_SHORT if short else SFX_PAJAMA_SONG).play()


class NoteShot:
    def __init__(self, x, y, target, owner, col):
        self.x, self.y, self.target, self.owner, self.col = x, y, target, owner, col
        a = math.atan2(target.y - y, target.x - x) + random.uniform(-0.7, 0.7)
        self.a, self.life, self.alive, self.t = a, 2.0, True, 0.0
        self.vx = self.vy = 0.0

    def update(self, dt, enemies, world):
        self.t += dt
        self.life -= dt
        if self.life <= 0 or not ARENA_RECT.collidepoint(self.x, self.y):
            self.alive = False
            return
        if self.target.alive:
            want = math.atan2(self.target.y - self.y, self.target.x - self.x)
            diff = (want - self.a + math.pi) % math.tau - math.pi
            self.a += max(-2.0 * dt, min(2.0 * dt, diff))
        self.x += (math.cos(self.a) * 330 + self.vx) * dt
        self.y += (math.sin(self.a) * 330 + self.vy) * dt
        for e in enemies:
            if e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < e.radius + 10:
                e.receive_damage(6.0 * self.owner.dmg_mult, self.owner, world)
                self.alive = False
                return

    def draw(self, surf):
        draw_note(surf, self.x, self.y + math.sin(self.t * 12) * 4, self.col, 1.0, self.t * 9)


BROOM = 88     # reach of a broom from a dancer's middle


def draw_broom(surf, x, y, a, length):
    ca, sa = math.cos(a), math.sin(a)
    p = lambda d, o=0.0: (x + ca * d - sa * o, y + sa * d + ca * o)
    n = length - 26
    pygame.draw.line(surf, (74, 54, 60), p(-20), p(n), 9)
    pygame.draw.line(surf, (196, 146, 96), p(-20), p(n), 5)
    head = [p(n - 2, -6), p(n - 2, 6), p(length, 17), p(length + 3, 0), p(length, -17)]
    pygame.draw.polygon(surf, (246, 208, 110), head)
    for o in (-9, 0, 9):
        pygame.draw.line(surf, (206, 158, 70), p(n + 4, o * 0.4), p(length - 1, o), 2)
    pygame.draw.polygon(surf, (74, 54, 60), head, 3)
    pygame.draw.line(surf, (226, 92, 104), p(n + 2, -7), p(n + 2, 7), 5)


class Dancer(SquadMember):
    broom, broom_out = None, False

    def draw(self, surf, enemies):
        if self.alive and self.broom is not None:
            if self.broom_out:      # one clean sweep behind the broom
                box = pygame.Rect(0, 0, BROOM * 2, BROOM * 2)
                box.center = (int(self.x), int(self.y))
                pygame.draw.arc(surf, self.color, box, -self.broom, -self.broom + 1.3, 6)
            draw_broom(surf, self.x, self.y, self.broom, BROOM)
        super().draw(surf, enemies)

    def __init__(self, i, x, y):
        super().__init__(TYPES[i], x, y, 115 / HP_MULT, COLS[i], 23, 205.0)


class PajamaTeam(SquadTeam):
    MOVES, CD = ("conga", "broom", "sing"), 2.1

    def make(self, i, x, y):
        return Dancer(i, x, y)

    def update(self, dt, enemies, world):
        down = sum(not f.alive for f in self.fighters)
        if down > getattr(self, "down", 0):
            for f in self.fighters:
                if f.alive:
                    gain = 15.0 * (down - getattr(self, "down", 0))
                    f.hp = min(f.max_hp, f.hp + gain)
                    world["popups"].append(FloatingPopup(f.x, f.y - 34, f"+{int(gain)}", HP_GREEN, WHITE, 18))
            SFX_HEAL.play()
        self.down = down
        for f in self.fighters:
            f.dmg_mult = 1.15 * (1.0 + 0.17 * down)   # 1.15 = flat +15% buff on every move
        super().update(dt, enemies, world)

    def begin(self, world):
        if self.move == "sing":
            sing(short=True)
        SFX_EVENT.play()

    def beat(self):
        """True on the frame a new beat lands."""
        b = int(self.t / BEAT)
        if b != self.m.get("b", 0):
            self.m["b"] = b
            return b
        return 0

    def groove(self, crew):
        for i, f in enumerate(crew):
            f.hop = abs(math.sin((self.t / BEAT + i * 0.5) * math.pi)) * 13

    def step_conga(self, dt, crew, tgt, living, world):
        self.groove(crew)
        lead = crew[0]
        if self.t < 0.75:                                   # line up behind the leader
            a = math.atan2(tgt.y - lead.y, tgt.x - lead.x)
            self.m["a"] = a
            for i, f in enumerate(crew[1:], 1):
                f.go(lead.x - math.cos(a) * 46 * i, lead.y - math.sin(a) * 46 * i, 430, dt)
            self.m["path"] = [(f.x, f.y) for f in reversed(crew)]
            return False
        a = self.m["a"]
        if not self.m.get("past"):                          # steer until the leader has gone through
            want = math.atan2(tgt.y - lead.y, tgt.x - lead.x)
            diff = (want - a + math.pi) % math.tau - math.pi
            a = self.m["a"] = a + max(-3.4 * dt, min(3.4 * dt, diff))
        lead.x += math.cos(a) * 470 * dt
        lead.y += math.sin(a) * 470 * dt
        wall = lead.clamp_to_walls()
        self.m["path"].append((lead.x, lead.y))
        for i, f in enumerate(crew[1:], 1):
            j = len(self.m["path"]) - 1 - int(46 * i / 7.8)
            f.go(*self.m["path"][max(0, j)], 560, dt)
        hit = self.m.setdefault("hit", {})
        for f in crew:
            for e in living:
                if (f, e) not in hit and math.hypot(e.x - f.x, e.y - f.y) < e.radius + f.radius + 3:
                    hit[(f, e)] = True
                    e.receive_damage(10.0 * f.dmg_mult, f, world)
                    e.apply_knockback(math.cos(a) * 130, math.sin(a) * 130, f)
                    if f is lead:
                        self.m["past"] = True
        return self.t > 2.3 or (wall and self.t > 1.5)

    def step_broom(self, dt, crew, tgt, living, world):
        """Old hunter habits: everyone whips out a broom and spins on the spot."""
        down = sum(not f.alive for f in self.fighters)
        hit = self.m.setdefault("hit", set())
        spinning = self.t > 0.3
        if spinning and not self.m.get("go"):
            self.m["go"] = True
            SFX_SPIN.play()
        for i, f in enumerate(crew):
            f.broom = i * 1.57 + (self.t * 3 if not spinning else 0.9 + (self.t - 0.3) * 17)
            f.broom_out = spinning
            if not spinning:
                continue
            for e in living:
                if (f, e) not in hit and not e.in_air and math.hypot(e.x - f.x, e.y - f.y) < BROOM + e.radius:
                    hit.add((f, e))
                    e.receive_damage(20.0 + 10.0 * down, f, world)      # flat: no other bonus on top
                    a = math.atan2(e.y - f.y, e.x - f.x)
                    e.apply_knockback(math.cos(a) * 420, math.sin(a) * 420, f)
        return self.t > 1.15

    def stop(self):
        super().stop()
        for f in self.fighters:
            f.broom = None

    def step_sing(self, dt, crew, tgt, living, world):
        self.groove(crew)
        for f in crew:
            f.move_and_bounce(dt, speed_override=70)
        b = self.beat()
        if b:
            for f in crew:
                world["projectiles"].append(NoteShot(f.x, f.y - 10, tgt, f, f.color))
            SFX_SEED.play()
        return b >= 3


for _t, _c, _n in zip(TYPES, COLS, ("Green", "Pink", "Purple", "White")):
    register_sprite(_t, _c, image=_t.lower(), name=f"{_n} Pajama", token="P")
register_roster("PAJAMA", [("Pajama ", COLS[1]), ("Party", COLS[2])], PajamaTeam, bar_colors=(COLS[1], COLS[2]), portraits=TYPES)
