"""
TEAM COMBOS (2v2 only). Certain pairs on the same side share a joint super: when one of them has a full SUPER bar
and the partner has at least half, both bars are spent on one bigger move.

Add one:  @combo("KEY_A", "KEY_B", "NAME", "tag line")  on a Combo subclass (self.a = KEY_A's ball, self.b = KEY_B's).
"""
import math
import random

import pygame

from .audio import *
from .config import ARENA_RECT, WHITE
from .drawing import draw_ball_avatar
from .fighters.goblin import draw_sack
from .fighters.pajama import draw_broom
from .juice import glow, steal
from .stages import FULL, star_poly
from .supers import READY, Super, _sprite, boom, launch

COMBOS = {}          # frozenset of two roster keys -> class
PARTNER_NEEDS = 50   # SUPER the partner must have


def combo(a, b, name, tag):
    def deco(cls):
        cls.keys, cls.title, cls.tag = (a, b), name, tag
        COMBOS[frozenset((a, b))] = cls
        return cls
    return deco


def combo_for(a, b):
    return COMBOS.get(frozenset((a, b))) if a != b else None


def partners(key):
    """-> [(partner key, combo class)] for the Character Journal."""
    return [(next(k for k in pair if k != key), cls) for pair, cls in COMBOS.items() if key in pair]


def _caster(team, world):
    if team.info["key"] == "WITCH" and any(d.left > 0 and d.owner in team.fighters for d in world["effigies"]):
        return None
    if any(f.core and f.alive and f.grabbed_by for f in team.fighters):
        return None
    return next((f for f in team.fighters if f.core and f.alive and not f.in_air and f.stun_timer <= 0 and f.state in READY), None)


def try_combo(world, team, sides):
    """team has a full bar. Fires its joint super if the partner is ready too."""
    side = next((s for s in sides if team in getattr(s, "subs", ())), None)
    if side is None or len(side.subs) != 2:
        return False
    mate = side.subs[1] if side.subs[0] is team else side.subs[0]
    cls = combo_for(team.info["key"], mate.info["key"])
    if cls is None or mate.meter < PARTNER_NEEDS:
        return False
    c1, c2 = _caster(team, world), _caster(mate, world)
    if c1 is None or c2 is None:
        return False
    mate.meter = 0.0
    launch(world, team, c1, cls)
    s = world["super"]
    s.team2, s.partner = mate, c2
    first = team.info["key"] == cls.keys[0]
    s.a, s.b = (c1, c2) if first else (c2, c1)
    s.ta, s.tb = (team, mate) if first else (mate, team)
    for t in (team, mate):
        t.stats["combos"] = t.stats.get("combos", 0) + 1
    return True


class Combo(Super):
    dur, dim, is_combo = 3.8, 0.6, True

    def start(self, enemies, world):
        self.crew = [f for t in (self.ta, self.tb) for f in t.fighters if f.alive and f.core]
        self.hold(*self.crew, armor=0.25)
        self.cd = {}
        self.begin(enemies, world)

    def begin(self, enemies, world):
        pass

    def update(self, dt, enemies, world):
        if not self.owner.alive:          # the partner can finish the job
            self.owner = next((f for f in self.crew if f.alive), self.owner)
        if not self.owner.alive:
            self.release(world)
            self.alive = False
            return
        super().update(dt, enemies, world)

    # helpers
    def tap(self, e, key, gap, dt=0.0):
        """True if this source may hurt this foe again (at most once every `gap` seconds)."""
        if self.t - self.cd.get((e, key), -9) < gap:
            return False
        self.cd[(e, key)] = self.t
        return True

    def splash(self, live, world, x, y, r, dmg, kb=0.0, daze=0.0):
        for e in live:
            d = math.hypot(e.x - x, e.y - y) or 1
            if d < r + e.radius:
                self.hit(e, dmg, world, (e.x - x) / d * kb, (e.y - y) / d * kb, daze)

    def go(self, f, x, y, k):
        f.x += (x - f.x) * min(1, k)
        f.y += (y - f.y) * min(1, k)
        f.clamp_to_walls()

    def ball(self, surf, f, dy=0.0, r=None, rot=0.0):
        if f.alive:
            _sprite(surf, f.type, f.x, f.y - dy, r or f.radius, 255, rot)

    def others(self, surf, skip=()):
        for f in self.crew:
            if f not in skip:
                self.ball(surf, f)


@combo("DUO", "USAGI", "THREE BEST FRIENDS", "all together now!")
class Trio(Combo):
    """They take turns dashing through the target, faster and faster, then all crash in from three sides."""
    dur = 4.0

    def begin(self, enemies, world):
        self.turn, self.dash, self.next = 0, None, 0.1

    def tick(self, dt, live, world):
        g = [f for f in self.crew if f.alive]
        if self.t > 3.2:                                  # final huddle
            e = self.near(live, *self.spot)
            self.spot = (e.x, e.y)
            for i, f in enumerate(g):
                a = i * math.tau / len(g) + self.t * 2
                self.go(f, e.x + math.cos(a) * 118, e.y + math.sin(a) * 118, dt * 12)
            e.stun_timer = max(e.stun_timer, 0.1)
            return
        self.next -= dt
        if self.next <= 0 or self.dash is None:
            f = g[self.turn % len(g)]
            self.turn += 1
            e = random.choice(live)
            a = math.atan2(e.y - f.y, e.x - f.x)
            self.dash = [f, a, set()]
            self.spot = (e.x, e.y)
            self.next = max(0.17, 0.36 - self.turn * 0.018)
            SFX_WHOOSH.play()
        f, a, done = self.dash
        f.x += math.cos(a) * 1250 * dt
        f.y += math.sin(a) * 1250 * dt
        f.clamp_to_walls()
        for e in live:
            if e not in done and math.hypot(e.x - f.x, e.y - f.y) < e.radius + f.radius + 6:
                done.add(e)
                self.hit(e, 4, world)

    def finish(self, live, world):
        x, y = self.spot
        for f in self.crew:
            self.go(f, x, y, 0.6)
        boom(world, x, y, 180, (255, 200, 120))
        self.splash(live, world, x, y, 130, 18, 1100)

    def draw(self, surf):
        if self.t <= 3.2:
            f, a, _ = self.dash or (self.crew[0], 0, 0)
            for k in range(1, 6):
                glow(surf, f.x - math.cos(a) * k * 24, f.y - math.sin(a) * k * 24, 46 - k * 5, f.color, 0.9 - k * 0.13)
        self.others(surf)


@combo("MOMONGA", "KANI", "FLYING STORY TIME", "read it to me. faster.")
class StoryTime(Combo):
    """Kani reads aloud in the middle while Momonga rides a giant open book back and forth, then it snaps shut."""
    dur = 4.3

    def begin(self, enemies, world):
        self.lane, self.dir, self.shut = None, 1, None
        self.passes = 0

    def tick(self, dt, live, world):
        m = self.a
        self.go(self.b, ARENA_RECT.centerx, ARENA_RECT.centery, dt * 7)
        if self.t < 3.3:
            if self.lane is None:
                self.dir = 1 if m.x < ARENA_RECT.centerx else -1
                self.bx = FULL.left - 60 if self.dir > 0 else FULL.right + 60
                self.lane = random.choice(live).y
                self.passes += 1
                SFX_WHOOSH.play()
            self.bx += self.dir * 980 * dt
            m.x, m.y = max(FULL.left + 30, min(FULL.right - 30, self.bx)), max(FULL.top + 50, self.lane - 14)
            for e in live:
                if abs(e.x - self.bx) < 62 + e.radius and abs(e.y - self.lane) < 34 + e.radius and self.tap(e, self.passes, 9):
                    self.hit(e, 8, world, self.dir * 420, random.uniform(-200, 200))
            if not FULL.left - 70 < self.bx < FULL.right + 70:
                self.lane = None
        else:
            if self.shut is None:
                self.shut = self.near(live)
                SFX_WARN.play()
            e = self.shut
            e.stun_timer = max(e.stun_timer, 0.1)
            self.go(m, e.x, e.y - 120, dt * 8)

    def finish(self, live, world):
        e = self.shut or self.near(live)
        boom(world, e.x, e.y, 170, (190, 240, 255))
        self.splash(live, world, e.x, e.y, 95, 20, 900, 0.8)

    def draw(self, surf):
        self.others(surf, (self.a,))
        if self.t < 3.3 and self.lane is not None:
            x, y = self.bx, self.lane
            flap = math.sin(self.t * 16) * 12
            for s in (-1, 1):
                page = [(x, y + 8), (x + s * 34, y - 6 - flap * 0.4), (x + s * 70, y - flap), (x + s * 70, y + 22 - flap), (x, y + 26)]
                pygame.draw.polygon(surf, (255, 250, 232), page)
                pygame.draw.polygon(surf, (150, 92, 72), page, 4)
                for k in range(2):
                    pygame.draw.line(surf, (190, 180, 170), (x + s * 14, y + 12 + k * 7), (x + s * 56, y + 6 + k * 7 - flap * 0.7), 2)
        elif self.shut is not None:       # two covers closing on the target
            e, u = self.shut, min(1.0, (self.t - 3.3) / 0.95)
            gap = 150 * (1 - u ** 3) + 8
            for s in (-1, 1):
                r = pygame.Rect(0, 0, 26, 170)
                r.center = (int(e.x + s * (gap + 13)), int(e.y))
                pygame.draw.rect(surf, (196, 92, 84), r, border_radius=6)
                pygame.draw.rect(surf, (255, 250, 232), (r.x + (0 if s > 0 else 18), r.y + 8, 8, r.height - 16))
                pygame.draw.rect(surf, (74, 54, 60), r, 3, border_radius=6)
        self.ball(surf, self.a)


def draw_can(surf, x, y, rot, k=1.0):
    ca, sa = math.cos(rot), math.sin(rot)
    p = lambda a, b: (x + (a * ca - b * sa) * k, y + (a * sa + b * ca) * k)
    body = [p(-11, -17), p(11, -17), p(11, 17), p(-11, 17)]
    pygame.draw.polygon(surf, (250, 206, 92), body)
    pygame.draw.polygon(surf, WHITE, [p(-11, -5), p(11, -5), p(11, 6), p(-11, 6)])
    pygame.draw.polygon(surf, (84, 60, 60), body, 3)


@combo("RAKKO", "KURIMANJU", "LAST ROUND", "one for you. one for the sword.")
class LastRound(Combo):
    """Kurimanju tosses cans at the foes; Rakko blinks over and slices each one open in mid-air."""
    dur = 4.2

    def begin(self, enemies, world):
        self.cans, self.n, self.next, self.cut = [], 0, 0.1, []

    def tick(self, dt, live, world):
        self.next -= dt
        if self.next <= 0 and self.n < 7:
            e = live[self.n % len(live)]
            self.cans.append([self.b.x, self.b.y, e, 0.0, 0.46])
            self.n += 1
            self.next = 0.44
            SFX_WHOOSH.play()
        for c in list(self.cans):
            c[3] += dt
            if not c[2].alive:
                c[2] = self.near(live)
            if c[3] >= c[4]:
                x, y = c[2].x + random.uniform(-18, 18), c[2].y + random.uniform(-18, 18)
                self.cans.remove(c)
                a = random.uniform(0, math.tau)
                self.a.x, self.a.y = x + math.cos(a) * 74, y + math.sin(a) * 74
                self.a.clamp_to_walls()
                self.cut.append([x, y, a, 0.0])
                SFX_SLASH.play()
                boom(world, x, y, 90, (255, 214, 110), 4, False)
                self.splash(live, world, x, y, 74, 6.5, 260)
        for c in self.cut:
            c[3] += dt
        self.cut = [c for c in self.cut if c[3] < 0.28]
        if self.t > 3.6:
            self.go(self.a, self.b.x + 46, self.b.y, dt * 14)

    def finish(self, live, world):
        x, y = self.b.x + 22, self.b.y
        boom(world, x, y, 260, (255, 222, 120))
        self.splash(live, world, x, y, 220, 12, 900)

    def draw(self, surf):
        self.others(surf)
        for x0, y0, e, t, d in self.cans:
            u = t / d
            draw_can(surf, self.b.x + (e.x - self.b.x) * u, self.b.y + (e.y - self.b.y) * u - math.sin(u * math.pi) * 90, u * 9)
        for x, y, a, t in self.cut:
            k = 1 - t / 0.28
            dx, dy = math.cos(a) * 105, math.sin(a) * 105
            pygame.draw.line(surf, (255, 214, 110), (x - dx, y - dy), (x + dx, y + dy), max(1, int(14 * k)))
            pygame.draw.line(surf, WHITE, (x - dx, y - dy), (x + dx, y + dy), max(1, int(6 * k)))
        if self.t > 3.6:
            draw_can(surf, self.b.x + 16, self.b.y - 34, 0.35)
            draw_can(surf, self.b.x + 38, self.b.y - 34, -0.35)


@combo("CHIIKABU", "RAKKO", "BEETLE CAVALRY", "giddy up.")
class Cavalry(Combo):
    """Rakko rides Chiikabu from wall to wall, sword out. Every bounce re-aims at a foe."""
    dur = 4.2

    def begin(self, enemies, world):
        self.go_a, self.wait, self.n = 0.0, 0.0, 0
        self.aim(enemies)

    def aim(self, live):
        live = [e for e in live if e.alive]
        if live:
            e, c = random.choice(live), self.a
            self.go_a = math.atan2(e.y - c.y, e.x - c.x)
        self.n += 1

    def tick(self, dt, live, world):
        c, r = self.a, self.b
        if self.wait > 0:
            self.wait -= dt
        else:
            c.x += math.cos(self.go_a) * 900 * dt
            c.y += math.sin(self.go_a) * 900 * dt
            x, y = c.x, c.y
            c.clamp_to_walls()
            if abs(x - c.x) + abs(y - c.y) > 1:
                self.aim(live)
                self.wait = 0.14
                world["shake"] = max(world["shake"], 6)
                SFX_WHOOSH.play()
        r.x, r.y = c.x, c.y - c.radius - 8
        for e in live:
            if math.hypot(e.x - c.x, e.y - c.y) < e.radius + c.radius + 26 and self.tap(e, self.n, 9):
                SFX_SLASH.play()
                self.hit(e, 6.5, world, math.cos(self.go_a) * 620, math.sin(self.go_a) * 620)

    def finish(self, live, world):
        c = self.a
        self.b.x, self.b.y = c.x + 40, c.y
        boom(world, c.x, c.y, 190, (255, 190, 120))
        self.splash(live, world, c.x, c.y, 160, 12, 1000)

    def draw(self, surf):
        c, a = self.a, self.go_a
        for k in range(1, 6):
            glow(surf, c.x - math.cos(a) * k * 26, c.y - math.sin(a) * k * 26, 54 - k * 6, (255, 170, 90), 0.9 - k * 0.14)
        self.ball(surf, c, 0, c.radius * 1.2)
        self.ball(surf, self.b, abs(math.sin(self.t * 14)) * 6)
        s = self.t * 12
        x, y = c.x + math.cos(a) * 18, c.y - c.radius - 4
        tip = (x + math.cos(a + math.sin(s) * 0.7) * 74, y + math.sin(a + math.sin(s) * 0.7) * 74)
        pygame.draw.line(surf, (74, 60, 90), (x, y), tip, 11)
        pygame.draw.line(surf, (236, 244, 255), (x, y), tip, 6)
        self.others(surf, (c, self.b))


@combo("SHISA", "ODE", "MOUNTAIN RAMEN", "extra, extra, extra large")
class MountainRamen(Combo):
    """Shisa throws in the toppings while Ode lifts a bowl that keeps growing. Then he drops it."""
    dur = 4.2

    def begin(self, enemies, world):
        self.tops, self.n, self.next, self.mark = [], 0, 0.2, None

    def tick(self, dt, live, world):
        o, s = self.b, self.a
        self.go(s, o.x - 90 if o.x > ARENA_RECT.centerx else o.x + 90, o.y + 30, dt * 6)
        self.next -= dt
        if self.next <= 0 and self.t < 2.7:
            self.next = 0.24
            e = live[self.n % len(live)]
            self.n += 1
            self.tops.append([s.x, s.y, e, 0.0, self.n % 3])
            SFX_WHOOSH.play()
        for p in list(self.tops):
            p[3] += dt
            e = p[2]
            d = math.hypot(e.x - p[0], e.y - p[1]) or 1
            p[0] += (e.x - p[0]) / d * 640 * dt
            p[1] += (e.y - p[1]) / d * 640 * dt
            if d < e.radius + 12 or p[3] > 1.4 or not e.alive:
                self.hit(e, 2.6, world)
                self.tops.remove(p)
        if self.t > 2.9:
            if self.mark is None:
                e = self.near(live)
                self.mark = [e.x, e.y]
                SFX_WARN.play()
            e = self.near(live, *self.mark)       # the shadow creeps after them, slowly
            d = math.hypot(e.x - self.mark[0], e.y - self.mark[1]) or 1
            k = min(d, 95 * dt)
            self.mark = [self.mark[0] + (e.x - self.mark[0]) / d * k, self.mark[1] + (e.y - self.mark[1]) / d * k]

    def finish(self, live, world):
        x, y = self.mark or (self.b.x, self.b.y)
        boom(world, x, y, 250, (255, 190, 110), 17)
        self.splash(live, world, x, y, 150, 32, 1100, 0.6)

    def draw(self, surf):
        o = self.b
        self.others(surf)
        for x, y, e, t, k in self.tops:
            if k == 0:
                pygame.draw.circle(surf, WHITE, (int(x), int(y)), 11)
                pygame.draw.circle(surf, (250, 140, 170), (int(x), int(y)), 6, 3)
            elif k == 1:
                pygame.draw.ellipse(surf, WHITE, (x - 11, y - 9, 22, 18))
                pygame.draw.circle(surf, (250, 186, 70), (int(x), int(y)), 6)
            else:
                pygame.draw.rect(surf, (60, 92, 70), (x - 9, y - 11, 18, 22), border_radius=2)
            pygame.draw.circle(surf, (84, 60, 60), (int(x), int(y)), 12, 2)
        w = 60 + 170 * min(1.0, self.t / 2.7)
        bx, by = o.x, o.y - o.radius - w * 0.22
        if self.mark:
            u = min(1.0, (self.t - 2.9) / 1.3)
            pygame.draw.circle(surf, (255, 120, 110), (int(self.mark[0]), int(self.mark[1])), 150, 4)
            bx += (self.mark[0] - bx) * u
            by += (self.mark[1] - by) * u - math.sin(u * math.pi) * 230
        h = w * 0.42
        pygame.draw.polygon(surf, (222, 84, 84), [(bx - w / 2, by - h / 2), (bx + w / 2, by - h / 2), (bx + w * 0.26, by + h / 2), (bx - w * 0.26, by + h / 2)])
        pygame.draw.polygon(surf, (84, 50, 56), [(bx - w / 2, by - h / 2), (bx + w / 2, by - h / 2), (bx + w * 0.26, by + h / 2), (bx - w * 0.26, by + h / 2)], 4)
        r = pygame.Rect(0, 0, int(w), int(w * 0.26))
        r.center = (int(bx), int(by - h / 2))
        pygame.draw.ellipse(surf, (250, 204, 120), r)
        for i in range(4):
            pygame.draw.arc(surf, (255, 240, 190), r.inflate(-20 - i * w * 0.16, -6 - i * 5), 0.3 + i, 2.6 + i, 3)
        pygame.draw.ellipse(surf, (84, 50, 56), r, 4)


@combo("SIREN", "ANOKO", "SURF'S UP", "hang on. or don't.")
class SurfsUp(Combo):
    """Three big waves cross the arena, one after the other, with Anoko riding the crest."""
    dur = 4.3
    N, LEN = 3, 1.3

    def begin(self, enemies, world):
        self.k = -1
        self.dir, self.x = 1, FULL.left
        self.y = ARENA_RECT.centery

    def tick(self, dt, live, world):
        k = min(self.N - 1, int(self.t / self.LEN))
        if k != self.k:
            self.k, self.dir = k, (1 if k % 2 == 0 else -1)
            self.y = random.choice(live).y
            SFX_WHOOSH.play()
        u = min(1.0, (self.t - k * self.LEN) / (self.LEN - 0.1))
        span = FULL.width + 160
        self.x = FULL.left - 80 + span * u if self.dir > 0 else FULL.right + 80 - span * u
        a = self.b
        e = self.near(live, self.x, self.y)
        self.y += (e.y - self.y) * min(1, dt * 3)
        a.x, a.y = max(FULL.left + 34, min(FULL.right - 34, self.x)), max(FULL.top + 40, min(FULL.bottom - 40, self.y))
        for e in live:
            if abs(e.x - self.x) < 34 + e.radius:
                if self.tap(e, ("w", k), 9):
                    self.hit(e, 5, world, self.dir * 900, 0)
                if abs(e.y - a.y) < e.radius + a.radius and self.tap(e, ("a", k), 9):
                    self.hit(e, 6, world, self.dir * 500, 0)

    def finish(self, live, world):
        a = self.b
        boom(world, a.x, a.y, 200, (130, 210, 250))
        self.splash(live, world, a.x, a.y, 150, 10, 900)

    def draw(self, surf):
        self.others(surf, (self.b,))
        clip = surf.get_clip()
        surf.set_clip(FULL.clip(clip))
        d = self.dir
        for off, col in ((-74, (90, 170, 226)), (-42, (126, 200, 242)), (-10, (182, 230, 252))):
            pts = [(self.x + d * (off + 14 * math.sin(y * 0.045 + self.t * 9 + off)), y) for y in range(FULL.top, FULL.bottom + 24, 24)]
            back = self.x + d * (off - 34)
            pygame.draw.polygon(surf, col, pts + [(back, FULL.bottom + 24), (back, FULL.top)])
        for y in range(FULL.top + 10, FULL.bottom, 40):
            pygame.draw.circle(surf, WHITE, (int(self.x + d * (4 + 14 * math.sin(y * 0.045 + self.t * 9 - 10))), y), 9)
        surf.set_clip(clip)
        a = self.b
        board = pygame.Rect(0, 0, 104, 22)
        board.center = (int(a.x), int(a.y + a.radius))
        pygame.draw.ellipse(surf, (255, 168, 190), board)
        pygame.draw.ellipse(surf, (84, 60, 90), board, 3)
        self.ball(surf, a, 4, a.radius * 1.15, math.sin(self.t * 8) * 10)


@combo("GOBLIN", "BLACK_STAR", "STOLEN WISHES", "finders keepers")
class StolenWishes(Combo):
    """Black Star shakes stars out of the sky; the goblins scoop them up and pelt everyone with them."""
    dur = 4.3

    def begin(self, enemies, world):
        self.shots, self.next, self.n = [], 0.15, 0

    def tick(self, dt, live, world):
        self.go(self.b, ARENA_RECT.centerx, ARENA_RECT.centery - 120, dt * 6)
        gang = [f for f in self.ta.fighters if f.alive] or [self.b]
        for i, f in enumerate(gang):
            if f is not self.b:
                a = i * math.tau / len(gang) + self.t * 2.4
                self.go(f, ARENA_RECT.centerx + math.cos(a) * 200, ARENA_RECT.centery + math.sin(a) * 270, dt * 7)
        self.next -= dt
        if self.next <= 0 and self.t < 3.5:
            self.next = 0.19
            f, e = gang[self.n % len(gang)], live[self.n % len(live)]
            self.n += 1
            lead = 0.42
            self.shots.append([f.x, f.y, e.x + e.vx * lead * 0.7, e.y + e.vy * lead * 0.7, 0.0, lead, f])
            SFX_COIN.play()
        for s in list(self.shots):
            s[4] += dt
            if s[4] >= s[5]:
                self.shots.remove(s)
                boom(world, s[2], s[3], 60, (255, 224, 120), 2, False)
                for e in live:
                    if math.hypot(e.x - s[2], e.y - s[3]) < 46 + e.radius and self.hit(e, 3.6, world):
                        steal(world, e, None, 2.0)
                        if s[6].alive:
                            s[6].hp = min(s[6].max_hp, s[6].hp + 2.0)

    def finish(self, live, world):
        e = self.near(live)
        boom(world, e.x, e.y, 180, (255, 224, 120), 14)
        self.splash(live, world, e.x, e.y, 100, 13, 900)

    def draw(self, surf):
        b = self.b
        glow(surf, b.x, b.y, 110, (190, 150, 255), 0.7)
        self.others(surf)
        for f in self.ta.fighters:
            if f.alive:
                draw_sack(surf, f.x + 14, f.y - 16, 0.9)
        for x0, y0, x1, y1, t, d, _ in self.shots:
            u = t / d
            x, y = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u - math.sin(u * math.pi) * 70
            glow(surf, x, y, 30, (255, 220, 120), 0.8)
            star_poly(surf, int(x), int(y), 13, (255, 226, 110), t * 9, (84, 60, 60))


@combo("WITCH", "PAJAMA", "WITCHING HOUR", "brooms are for flying!")
class WitchingHour(Combo):
    """She teaches the whole party to ride. One long line of brooms loops around the arena, straight through you."""
    dur = 4.4

    def begin(self, enemies, world):
        self.path, self.ang = [], random.uniform(0, math.tau)
        self.line = [self.a] + [f for f in self.tb.fighters if f.alive]
        self.hx, self.hy = self.a.x, self.a.y

    def tick(self, dt, live, world):
        self.line = [f for f in self.line if f.alive] or [self.owner]
        e = self.near(live, self.hx, self.hy)
        want = math.atan2(e.y - self.hy, e.x - self.hx) + math.sin(self.t * 3.2) * 0.8
        diff = (want - self.ang + math.pi) % math.tau - math.pi
        self.ang += max(-4.6 * dt, min(4.6 * dt, diff))      # wide, swoopy turns
        self.hx += math.cos(self.ang) * 560 * dt
        self.hy += math.sin(self.ang) * 560 * dt
        if not ARENA_RECT.inflate(-60, -60).collidepoint(self.hx, self.hy):
            self.hx = max(ARENA_RECT.left + 30, min(ARENA_RECT.right - 30, self.hx))
            self.hy = max(ARENA_RECT.top + 30, min(ARENA_RECT.bottom - 30, self.hy))
            self.ang += 5.5 * dt * (1 if diff >= 0 else -1)
        self.path.insert(0, (self.hx, self.hy, self.ang, self.t))
        del self.path[400:]
        self.rot = {}
        for i, f in enumerate(self.line):
            p = next((q for q in self.path if q[3] <= self.t - i * 0.13), self.path[-1])
            f.x, f.y, self.rot[f] = p[0], p[1], p[2]
            f.clamp_to_walls()
            for e in live:
                if math.hypot(e.x - f.x, e.y - f.y) < e.radius + f.radius + 8 and self.tap(e, f, 0.8):
                    self.hit(e, 3.4, world)

    def finish(self, live, world):
        boom(world, self.hx, self.hy, 200, (196, 150, 246))
        self.splash(live, world, self.hx, self.hy, 170, 15, 1000)

    def draw(self, surf):
        if not getattr(self, "rot", None):
            return self.others(surf)
        for q in self.path[::6][:14]:
            glow(surf, q[0], q[1], 34, (190, 150, 250), max(0.2, 0.8 - (self.t - q[3]) * 1.2))
        for f in reversed(self.line):
            if f.alive and f in self.rot:
                a = self.rot[f]
                draw_broom(surf, f.x - math.cos(a) * 14, f.y + 14 - math.sin(a) * 14, a + math.pi, 62)
                self.ball(surf, f)


assert all(len(k) == 2 for k in COMBOS)
