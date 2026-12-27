"""
SUPERS. Every team fills a SUPER bar by dealing/taking damage and grabbing coins; when it is full the
fight freezes for a cut-in and the fighter unleashes one of the moves below.

Add one for a new character:  @super_move("KEY", "NAME", "tag line")  on a Super subclass.
"""
import math
import random

import pygame

from .config import ARENA_RECT, WIDTH, HEIGHT, WHITE
from .audio import *
from .assets import get_avatar
from .drawing import draw_ball_avatar
from .effects import FloatingPopup, Particle
from .fonts import get_font, fit_font
from .juice import RAINBOW, HitSpark, Shock, Trail, glow, name_of, outlined, say
from .stages import FULL, star_poly
from .voices import play_voice
from .world_objects import DekatsuyoRunner

SUPERS = {}
CUTIN = 1.25


def super_move(key, name, tag):
    def deco(cls):
        SUPERS[key] = cls
        cls.title, cls.tag = name, tag
        return cls
    return deco


class Super:
    dur, dim = 3.0, 0.62

    def __init__(self, team, caster):
        self.team, self.owner = team, caster
        self.t, self.alive, self.held = 0.0, True, []

    # -- control helpers
    def hold(self, *fighters, armor=0.35, hidden=False):
        """Take over these balls: their own AI is paused until the super ends."""
        for f in fighters:
            f.update = lambda *a, **k: None
            f.armor, f.hidden = armor, hidden
            f.stun_timer = 0.0
            f.kb_vx = f.kb_vy = 0.0
            self.held.append(f)

    def release(self, world):
        for f in self.held:
            f.__dict__.pop("update", None)
            f.armor, f.hidden = 1.0, False
            f.clamp_to_walls()
        self.held = []
        if world.get("super") is self:
            world["super"] = None

    def hit(self, e, dmg, world, kx=0.0, ky=0.0, daze=0.0):
        if e.alive and not e.in_air and e.receive_damage(dmg, self.owner, world):
            if kx or ky:
                e.apply_knockback(kx, ky, self.owner, wall_damage=True)
            if daze:
                e.apply_daze(daze)
            return True
        return False

    # -- engine
    def update(self, dt, enemies, world):
        self.t += dt
        live = [e for e in enemies if e.alive]
        if self.t >= self.dur or not self.owner.alive or not live:
            self.finish(live, world)
            self.release(world)
            self.alive = False
            return
        self.tick(dt, live, world)

    def start(self, enemies, world):
        pass

    def tick(self, dt, live, world):
        pass

    def finish(self, live, world):
        pass

    def draw(self, surf):
        pass

    def near(self, live, x=None, y=None):
        x, y = (self.owner.x, self.owner.y) if x is None else (x, y)
        return min(live, key=lambda e: math.hypot(e.x - x, e.y - y))


def _sprite(surf, typ, x, y, r, alpha=255, rot=0.0):
    img = get_avatar(typ, max(10, int(r) // 4 * 4 * 2))
    if img is None:
        draw_ball_avatar(surf, typ, int(x), int(y), int(r))
        return
    if rot:
        img = pygame.transform.rotate(img, rot)
    if alpha < 255:
        img = img.copy() if not rot else img
        img.set_alpha(alpha)
    surf.blit(img, img.get_rect(center=(int(x), int(y))))


def boom(world, x, y, r, col, shake=10, sound=True):
    if sound:
        SFX_BOOM.play()
    world["shake"] = max(world["shake"], shake)
    world["effects"].append(Shock(x, y, r, col))
    world["effects_top"].append(HitSpark(x, y, min(360, r * 2.1), "yellow", 0.42))
    for _ in range(14):
        world["particles"].append(Particle(x, y, col, 330))


# ================================================================ the ten supers
@super_move("DUO", "BEST FRIEND TORNADO", "together, we can do it!")
class DuoSuper(Super):
    dur = 3.6

    def start(self, enemies, world):
        a, b = self.team.chiikawa, self.team.hachiware
        self.pair = [f for f in (a, b) if f.alive]
        self.types = [a.type, b.type]
        self.ghost = [not a.alive, not b.alive]
        self.all = (a, b)
        self.x = sum(f.x for f in self.pair) / len(self.pair)
        self.y = sum(f.y for f in self.pair) / len(self.pair)
        self.ang, self.r, self.cd = 0.0, 20.0, {}
        self.hold(*self.pair)
        for f in self.pair:
            f.hp = min(f.max_hp, f.hp + 15)
        play_voice("hachiware_oi", cooldown=0)
        if True in self.ghost:
            say(world, "Their friend is still with them...!", (190, 220, 255))

    def tick(self, dt, live, world):
        self.r = min(118.0, self.r + 90 * dt)
        self.ang += (5 + self.t * 3.4) * dt
        e = self.near(live, self.x, self.y)
        d = math.hypot(e.x - self.x, e.y - self.y) or 1
        s = min(d, 190 * dt)
        self.x += (e.x - self.x) / d * s
        self.y += (e.y - self.y) / d * s
        ends = []
        for i, f in enumerate(self.all):
            a = self.ang + i * math.pi
            px = max(ARENA_RECT.left + 29, min(ARENA_RECT.right - 29, self.x + math.cos(a) * self.r))
            py = max(ARENA_RECT.top + 29, min(ARENA_RECT.bottom - 29, self.y + math.sin(a) * self.r))
            ends.append((px, py))
            if not self.ghost[i]:
                f.x, f.y, f.weapon_angle = px, py, a
        self.ends = ends
        (x1, y1), (x2, y2) = ends
        L2 = (x2 - x1) ** 2 + (y2 - y1) ** 2 or 1
        for e in live:
            self.cd[e] = self.cd.get(e, 0) - dt
            u = max(0, min(1, ((e.x - x1) * (x2 - x1) + (e.y - y1) * (y2 - y1)) / L2))
            if self.cd[e] <= 0 and math.hypot(e.x - x1 - u * (x2 - x1), e.y - y1 - u * (y2 - y1)) < e.radius + 14:
                self.cd[e] = 0.27
                self.hit(e, 5.5, world)
                SFX_SLASH.play()

    def finish(self, live, world):
        if self.owner.alive:
            boom(world, self.x, self.y, 170, (255, 170, 200))
            for e in live:
                d = math.hypot(e.x - self.x, e.y - self.y) or 1
                if d < 170 + e.radius:
                    self.hit(e, 14, world, (e.x - self.x) / d * 1000, (e.y - self.y) / d * 1000)

    def draw(self, surf):
        if not hasattr(self, "ends"):
            return
        (x1, y1), (x2, y2) = self.ends
        for k in range(1, 9):
            a = self.ang - k * 0.13
            for i, col in enumerate(((255, 120, 165), (90, 150, 255))):
                glow(surf, self.x + math.cos(a + i * math.pi) * self.r, self.y + math.sin(a + i * math.pi) * self.r, 52 - k * 4, col, 1 - k * 0.1)
        for w, c in ((13, (255, 170, 205)), (6, WHITE)):
            pygame.draw.line(surf, c, (x1, y1), (x2, y2), w)
        glow(surf, (x1 + x2) / 2, (y1 + y2) / 2, 64, (255, 210, 235))
        for i in (0, 1):
            _sprite(surf, self.types[i], *self.ends[i], 31, 120 if self.ghost[i] else 255, math.degrees(-self.ang) % 360)


@super_move("MOMONGA", "LOOK AT ME!!!", "praise is mandatory")
class MomongaSuper(Super):
    dur, dim = 3.5, 0.78

    def start(self, enemies, world):
        o = self.owner
        self.sx, self.sy = o.x, o.y
        self.cd = 0.0
        self.hold(o, armor=0.2)
        play_voice("momonga_silly", "momonga_ushya", cooldown=0)

    def tick(self, dt, live, world):
        o, k = self.owner, min(1.0, self.t / 0.5)
        o.x, o.y = self.sx + (ARENA_RECT.centerx - self.sx) * k, self.sy + (ARENA_RECT.centery - self.sy) * k
        if self.t < 0.5:
            return
        self.cd -= dt
        for e in live:
            if e.in_air or e.grabbed_by:
                continue
            d = math.hypot(e.x - o.x, e.y - o.y) or 1
            hold = o.radius + e.radius + 34
            sp = (400 if d > hold else -60) * dt
            sw = 105 * dt
            e.x += (o.x - e.x) / d * sp - (o.y - e.y) / d * sw
            e.y += (o.y - e.y) / d * sp + (o.x - e.x) / d * sw
            e.cd_slow_timer = 0.2
            e.clamp_to_walls()
            if self.cd <= 0:
                self.hit(e, 4, world)
        if self.cd <= 0:
            self.cd = 0.42
            o.squash = 0.25
            SFX_BOUNCE.play()

    def finish(self, live, world):
        o = self.owner
        if o.alive:
            SFX_CHEER.play()
            play_voice("momonga_scream", cooldown=0)
            boom(world, o.x, o.y, 230, (120, 200, 255), 14)
            for e in live:
                d = math.hypot(e.x - o.x, e.y - o.y) or 1
                if d < 240:
                    self.hit(e, 26, world, (e.x - o.x) / d * 1350, (e.y - o.y) / d * 1350, 2.0)

    def draw(self, surf):
        o = self.owner
        cone = pygame.Surface((300, 560))
        cone.fill((0, 0, 0))
        k = min(1, self.t / 0.4)
        b = int(o.y - FULL.top)
        for i, c in enumerate(((52, 48, 26), (84, 78, 44))):
            w = (150 - i * 38) * k
            pygame.draw.polygon(cone, c, [(150 - 16, 0), (150 + 16, 0), (150 + w, b + 14), (150 - w, b + 14)])
            pygame.draw.ellipse(cone, c, (150 - w, b - 14, w * 2, 62))
        clip = surf.get_clip()
        surf.set_clip(FULL)
        surf.blit(cone, (int(o.x) - 150, FULL.top), special_flags=pygame.BLEND_RGB_ADD)
        surf.set_clip(clip)
        for i in range(10):
            a = self.t * 2.2 + i * math.tau / 10
            r = 74 + math.sin(self.t * 5 + i) * 12
            star_poly(surf, o.x + math.cos(a) * r, o.y + math.sin(a) * r * 0.8, 9, RAINBOW[i % 6], a, None)
        hop = abs(math.sin(self.t * 7.4)) * 22
        _sprite(surf, o.type, o.x, o.y - hop, o.radius * 1.25, 255, math.sin(self.t * 14.8) * 12)


@super_move("RAKKO", "THOUSAND-STAR SLASH", "...already over.")
class RakkoSuper(Super):
    dur, dim = 2.7, 0.9

    def start(self, enemies, world):
        self.hold(self.owner, armor=0.0, hidden=True)
        self.lines, self.cd = [], 0.1
        self.marks = {}
        for e in enemies:
            e.apply_stun(2.4, world)

    def tick(self, dt, live, world):
        self.cd -= dt
        if self.cd <= 0 and self.t < 1.9:
            self.cd = max(0.055, 0.2 - self.t * 0.085)
            e = random.choice(live)
            a = random.uniform(0, math.pi)
            L = random.uniform(190, 420)
            ox, oy = random.uniform(-16, 16), random.uniform(-16, 16)
            self.lines.append((e.x + ox - math.cos(a) * L, e.y + oy - math.sin(a) * L, e.x + ox + math.cos(a) * L, e.y + oy + math.sin(a) * L, self.t))
            self.marks[e] = self.marks.get(e, 0) + 1
            s = random.choice((-1, 1))
            self.owner.x, self.owner.y = e.x + math.cos(a) * 120 * s, e.y + math.sin(a) * 120 * s
            self.owner.clamp_to_walls()
            SFX_SLASH.play()
            world["effects_top"].append(HitSpark(e.x, e.y, 110, "white", 0.25))
        if self.t > 2.0:
            self.owner.hidden = False

    def finish(self, live, world):
        if self.owner.alive:
            cam = world.get("cam")
            if cam:
                cam.flash = 0.25
            SFX_HEAVY.play()
            for e in live:
                n = self.marks.get(e, 0)
                if n:
                    boom(world, e.x, e.y, 120, (255, 226, 130), 13)
                    self.hit(e, min(46, 8 + n * 2.7), world, random.uniform(-900, 900), random.uniform(-900, 900))

    def draw(self, surf):
        clip = surf.get_clip()
        surf.set_clip(FULL)
        for x1, y1, x2, y2, t0 in self.lines:
            age = self.t - t0
            w = max(1, int(9 - age * 26)) if age < 0.3 else 2
            if self.t > 2.45:
                w = int(3 + (self.t - 2.45) * 40)
            nx, ny = -(y2 - y1), x2 - x1
            L = math.hypot(nx, ny) or 1
            mx, my = (x1 + x2) / 2 + nx / L * w, (y1 + y2) / 2 + ny / L * w
            qx, qy = (x1 + x2) / 2 - nx / L * w, (y1 + y2) / 2 - ny / L * w
            pygame.draw.polygon(surf, (255, 222, 130) if age > 0.12 else WHITE, [(x1, y1), (mx, my), (x2, y2), (qx, qy)])
        surf.set_clip(clip)
        if self.t < 1.9 and self.lines:
            _sprite(surf, self.owner.type, self.owner.x, self.owner.y, self.owner.radius, 170)


@super_move("USAGI", "YAHA OVERDRIVE", "yaha! yaha! yaha! yaha!")
class UsagiSuper(Super):
    dur = 3.9

    def start(self, enemies, world):
        o = self.owner
        self.hold(o)
        self.b = []
        for i in range(6):
            a = i * math.tau / 6 + 0.3
            self.b.append([o.x, o.y, math.cos(a), math.sin(a), {}, []])
        play_voice("usagi_yaha", "usagi_unayaha", cooldown=0)
        self.v = 0.9

    def tick(self, dt, live, world):
        o = self.owner
        self.v -= dt
        if self.v <= 0:
            self.v = 0.85
            play_voice("usagi_yaha", "usagi_unayaha", "usagi_wula", "usagi_haiyaha", cooldown=0)
        r = o.radius
        sp = 620 + self.t * 90
        for i, b in enumerate(self.b):
            b[0] += b[2] * sp * dt
            b[1] += b[3] * sp * dt
            bounced = False
            if b[0] < ARENA_RECT.left + r or b[0] > ARENA_RECT.right - r:
                b[2], bounced = -b[2], True
            if b[1] < ARENA_RECT.top + r or b[1] > ARENA_RECT.bottom - r:
                b[3], bounced = -b[3], True
            b[0] = max(ARENA_RECT.left + r, min(ARENA_RECT.right - r, b[0]))
            b[1] = max(ARENA_RECT.top + r, min(ARENA_RECT.bottom - r, b[1]))
            if bounced:
                SFX_BOUNCE.play()
            b[5].append((b[0], b[1]))
            del b[5][:-7]
            for e in live:
                b[4][e] = b[4].get(e, 0) - dt
                if b[4][e] <= 0 and math.hypot(e.x - b[0], e.y - b[1]) < r + e.radius:
                    b[4][e] = 0.75
                    self.hit(e, 6.5, world, b[2] * 330, b[3] * 330)
                    e_a = math.atan2(b[1] - e.y, b[0] - e.x) + random.uniform(-0.5, 0.5)
                    b[2], b[3] = math.cos(e_a), math.sin(e_a)
        o.x, o.y = self.b[0][0], self.b[0][1]

    def draw(self, surf):
        for i, b in enumerate(self.b):
            for k, (x, y) in enumerate(b[5]):
                glow(surf, x, y, 16 + k * 5, RAINBOW[i], 0.25 + k * 0.1)
        for i, b in enumerate(self.b):
            _sprite(surf, self.owner.type, b[0], b[1], self.owner.radius, 255 if i == 0 else 205, (self.t * 900 + i * 60) % 360 // 15 * 15)


@super_move("ANOKO", "TOO BIG TO FAIL", "stomp. stomp. STOMP.")
class AnokoSuper(Super):
    dur, JUMP = 3.75, 1.05

    def start(self, enemies, world):
        self.hold(self.owner, armor=0.2)
        self.n, self.k = -1, 1.0
        self.cracks = []
        self.lift = 0.0

    def tick(self, dt, live, world):
        o = self.owner
        self.k = min(2.6, 1 + self.t * 4) if self.t < 3.3 else max(1.0, 2.6 - (self.t - 3.3) * 4)
        j = int((self.t - 0.45) / self.JUMP) if self.t > 0.45 else -1
        if j != self.n and j < 3:
            if self.n >= 0:
                self.land(live, world)
            self.n = j
            e = random.choice(live)
            self.a = (o.x, o.y)
            m = 78
            self.b = (max(ARENA_RECT.left + m, min(ARENA_RECT.right - m, e.x)), max(ARENA_RECT.top + m, min(ARENA_RECT.bottom - m, e.y)))
            SFX_JUMP.play()
        elif j >= 3 and self.n == 2:
            self.land(live, world)
            self.n = 3
        if 0 <= self.n < 3:
            p = min(1.0, ((self.t - 0.45) % self.JUMP) / self.JUMP)
            q = min(1.0, p * 1.15)
            o.x, o.y = self.a[0] + (self.b[0] - self.a[0]) * q, self.a[1] + (self.b[1] - self.a[1]) * q
            self.lift = math.sin(p ** 1.5 * math.pi) * 165
        else:
            self.lift = 0.0

    def land(self, live, world):
        o = self.owner
        boom(world, o.x, o.y, 175, (255, 176, 190), 18)
        cam = world.get("cam")
        if cam:
            cam.hitstop(0.07)
        self.cracks.append((o.x, o.y, [(random.uniform(0, math.tau), random.uniform(60, 130)) for _ in range(9)]))
        for e in live:
            d = math.hypot(e.x - o.x, e.y - o.y) or 1
            if d < 128 + e.radius:
                self.hit(e, 17, world, (e.x - o.x) / d * 950, (e.y - o.y) / d * 950, 1.0)

    def draw(self, surf):
        o = self.owner
        for x, y, cr in self.cracks:
            for a, L in cr:
                m = (x + math.cos(a + 0.2) * L * 0.5, y + math.sin(a + 0.2) * L * 0.4)
                pygame.draw.lines(surf, (30, 22, 44), False, [(x, y), m, (x + math.cos(a) * L, y + math.sin(a) * L * 0.8)], 4)
        r = o.radius * self.k
        if 0 <= self.n < 3:
            pygame.draw.circle(surf, (255, 104, 104), (int(self.b[0]), int(self.b[1])), 128, 3)
        w = int(r * 1.8 * (1 - self.lift / 420))
        pygame.draw.ellipse(surf, (16, 10, 30), (o.x - w // 2, o.y + r * 0.55, w, w // 3))
        _sprite(surf, o.type, o.x, o.y - self.lift, r)


@super_move("KURIMANJU", "LAST CALL GEYSER", "haaaaaah... that's the stuff")
class KuriSuper(Super):
    dur = 4.1

    def start(self, enemies, world):
        self.g, self.cd = [], 0.0
        self.hold(self.owner, armor=0.45)
        self.wave = 0

    def tick(self, dt, live, world):
        self.cd -= dt
        if self.cd <= 0 and self.wave < 4:
            self.cd = 0.78
            self.wave += 1
            spots = [(e.x + e.vx * 0.25, e.y + e.vy * 0.25) for e in live[:3]]
            while len(spots) < 5:
                spots.append((random.uniform(ARENA_RECT.left + 50, ARENA_RECT.right - 50), random.uniform(ARENA_RECT.top + 60, ARENA_RECT.bottom - 40)))
            for x, y in spots:
                self.g.append([max(ARENA_RECT.left + 40, min(ARENA_RECT.right - 40, x)), max(ARENA_RECT.top + 40, min(ARENA_RECT.bottom - 30, y)), -0.6, set()])
        for g in self.g:
            was = g[2]
            g[2] += dt
            if was < 0 <= g[2]:
                SFX_SPLASH.play()
                world["shake"] = max(world["shake"], 8)
            if 0 <= g[2] < 0.35:
                for e in live:
                    if e not in g[3] and math.hypot(e.x - g[0], e.y - g[1]) < 44 + e.radius:
                        g[3].add(e)
                        self.hit(e, 12, world, random.uniform(-420, 420), -720, 1.2)
        self.g = [g for g in self.g if g[2] < 0.9]

    def draw(self, surf):
        clip = surf.get_clip()
        surf.set_clip(FULL.inflate(0, 0))
        for x, y, t, _ in sorted(self.g, key=lambda g: g[1]):
            if t < 0:
                pygame.draw.ellipse(surf, (255, 206, 84), (x - 46, y - 20, 92, 40), 3)
                k = 1 + t / 0.6
                pygame.draw.ellipse(surf, (255, 236, 170), (x - 46 * k, y - 20 * k, 92 * k, 40 * k), 2)
                continue
            up = min(1.0, t / 0.12)
            fade = max(0.0, 1 - max(0, t - 0.4) / 0.5)
            h, w = 330 * up, 64 * fade
            if w < 4:
                continue
            for c, m in (((232, 160, 34), 1.0), ((255, 206, 78), 0.72), ((255, 244, 196), 0.3)):
                pygame.draw.rect(surf, c, (x - w * m / 2, y - h, w * m, h + 8), border_radius=int(w * m / 2))
            for i in range(9):
                a = i * 0.7
                bx = x + math.sin(a * 3 + t * 9) * (w * 0.62)
                by = y - h + (i * 41 + t * 260) % max(1, h) * 0.9
                pygame.draw.circle(surf, (255, 252, 238), (int(bx), int(by)), int(8 + 5 * math.sin(a)))
            pygame.draw.ellipse(surf, (255, 250, 232), (x - 50 * fade, y - 14, 100 * fade, 30))
        surf.set_clip(clip)
        o = self.owner
        glow(surf, o.x, o.y, 90, (255, 190, 80), 0.7)
        _sprite(surf, o.type, o.x, o.y - abs(math.sin(self.t * 6)) * 8, o.radius * 1.15, 255, math.sin(self.t * 6) * 14)


@super_move("SHISA", "ALL-YOU-CAN-EAT", "order up! order up! order up!")
class ShisaSuper(Super):
    dur, dim, under = 3.6, 0.35, True

    def start(self, enemies, world):
        self.cd, self.n = 0.0, 0

    def tick(self, dt, live, world):
        from .fighters.shisa import RamenBowlLob, YoroiRunner
        self.cd -= dt
        if self.cd <= 0 and self.n < 12:
            self.cd = 0.2
            self.n += 1
            e = random.choice(live)
            k = 0 if self.n % 3 == 0 else 1
            x = e.x + random.uniform(-150, 150) * k
            y = e.y + random.uniform(-150, 150) * k
            lob = RamenBowlLob(self.owner.x, self.owner.y, max(ARENA_RECT.left + 30, min(ARENA_RECT.right - 30, x)),
                               max(ARENA_RECT.top + 30, min(ARENA_RECT.bottom - 30, y)), self.owner, 9)
            lob.pool_life = 3.0
            world["projectiles"].append(lob)
            SFX_JUMP.play()
        if self.n == 12:
            self.n = 13
            for e in live[:2]:
                world["hazards"].append(YoroiRunner(e.x, e.y, self.owner, 20))

    def draw(self, surf):
        glow(surf, self.owner.x, self.owner.y, 80, (255, 170, 80), 0.6)


@super_move("KANI", "OVERDUE BOOKS", "the late fees are severe")
class KaniSuper(Super):
    dur = 3.7

    def start(self, enemies, world):
        o = self.owner
        self.hold(o, armor=0.4)
        self.cd, self.a = 0.45, random.uniform(0, 6)
        self.sx, self.sy = o.x, o.y

    def tick(self, dt, live, world):
        from .fighters.kani import BookProjectile, BookVolley, LetterProjectile, BOOK_COLORS
        o, k = self.owner, min(1.0, self.t / 0.4)
        o.x, o.y = self.sx + (ARENA_RECT.centerx - self.sx) * k, self.sy + (ARENA_RECT.centery - self.sy) * k
        self.cd -= dt
        if self.cd <= 0 and self.t < 3.0:
            self.cd = 0.13
            self.a += 0.47
            for i in range(2):
                b = BookProjectile(o.x, o.y, self.a + i * math.pi, o, BookVolley(), random.choice(BOOK_COLORS), bounces=1)
                b.damage = 6.0
                world["projectiles"].append(b)
            world["projectiles"].append(LetterProjectile(o.x, o.y, -self.a * 1.6, o))
            SFX_SEED.play()

    def draw(self, surf):
        o = self.owner
        for i in range(3):
            r = 52 + i * 17
            a = self.t * (2.5 - i) + i
            for k in range(8):
                x, y = o.x + math.cos(a + k * 0.785) * r, o.y + math.sin(a + k * 0.785) * r
                glow(surf, x, y, 16, (255, 130, 120) if k % 2 else (255, 220, 150), 0.8)
            pygame.draw.circle(surf, (255, 190, 170), (int(o.x), int(o.y)), r, 1)
        _sprite(surf, o.type, o.x, o.y - 6 - math.sin(self.t * 5) * 6, o.radius * 1.15)


class _Stampeder(DekatsuyoRunner):
    pass


@super_move("CHIIKABU", "STAMPEDE", "he called his cousins")
class ChiikabuSuper(Super):
    dur, dim = 3.9, 0.3

    def start(self, enemies, world):
        self.cd, self.n, self.run = 0.25, 0, []
        self.side = random.choice((-1, 1))

    def tick(self, dt, live, world):
        self.cd -= dt
        if self.cd <= 0 and self.n < 6:
            self.cd = 0.42
            self.n += 1
            gap = random.randrange(5)
            for i in range(5):
                if i == gap:
                    continue
                big = random.random() < 0.18
                y = ARENA_RECT.top + 50 + i * (ARENA_RECT.height - 90) / 4 + random.uniform(-20, 20)
                self.run.append([FULL.left - 50 if self.side > 0 else FULL.right + 50, y, 38 if big else 24, random.uniform(430, 540), set(), random.uniform(0, 6), big])
            SFX_WHOOSH.play()
            world["shake"] = max(world["shake"], 6)
        for r in self.run:
            r[0] += self.side * r[3] * dt
            if random.random() < dt * 9:
                world["particles"].append(Particle(max(FULL.left, min(FULL.right, r[0])), r[1] + r[2], (226, 206, 178), 70))
            for e in live:
                if e not in r[4] and math.hypot(e.x - r[0], e.y - r[1]) < r[2] + e.radius - 4:
                    r[4].add(e)
                    self.hit(e, 13 if r[6] else 7.5, world, self.side * 620, random.uniform(-200, 200))
        self.run = [r for r in self.run if FULL.left - 70 < r[0] < FULL.right + 70]

    def draw(self, surf):
        clip = surf.get_clip()
        surf.set_clip(FULL)
        for x, y, r, sp, _, ph, big in sorted(self.run, key=lambda q: q[1]):
            hop = abs(math.sin(self.t * 13 + ph)) * 15
            pygame.draw.ellipse(surf, (60, 44, 60), (x - r * 0.8, y + r * 0.7, r * 1.6, r * 0.4))
            _sprite(surf, "CHIIKABU_BIG" if big else "CHIIKABU", x, y - hop, r, 255, math.sin(self.t * 13 + ph) * 12)
        surf.set_clip(clip)


@super_move("SIREN", "MAELSTROM", "the sea takes everything back")
class SirenSuper(Super):
    dur, dim, under = 4.0, 0.7, True

    def start(self, enemies, world):
        e = self.near([x for x in enemies if x.alive] or [self.owner])
        self.x, self.y = (e.x + ARENA_RECT.centerx) / 2, (e.y + ARENA_RECT.centery) / 2
        self.cd = 0.5
        SFX_SPLASH.play()

    def tick(self, dt, live, world):
        self.cd -= dt
        pull = min(1.0, self.t / 0.6)
        for e in live:
            if e.in_air or e.grabbed_by:
                continue
            d = math.hypot(e.x - self.x, e.y - self.y) or 1
            s, w = 150 * pull * dt, 330 * pull * dt
            if d < 40:
                s = 0
            e.x += (self.x - e.x) / d * s - (self.y - e.y) / d * w
            e.y += (self.y - e.y) / d * s + (self.x - e.x) / d * w
            e.clamp_to_walls()
            if self.cd <= 0 and d < 215:
                self.hit(e, 3 + 4 * (1 - d / 215), world)
        if self.cd <= 0:
            self.cd = 0.4

    def finish(self, live, world):
        SFX_SPLASH.play()
        boom(world, self.x, self.y, 210, (120, 230, 240), 15)
        for e in live:
            d = math.hypot(e.x - self.x, e.y - self.y) or 1
            if d < 200:
                self.hit(e, 18, world, (e.x - self.x) / d * 1200, (e.y - self.y) / d * 1200, 1.5)

    def draw(self, surf):
        clip = surf.get_clip()
        surf.set_clip(ARENA_RECT)
        R = 225 * min(1, self.t / 0.6)
        for r, c in ((1.0, (18, 58, 108)), (0.8, (22, 86, 142)), (0.58, (28, 120, 172)), (0.36, (18, 70, 128)), (0.17, (8, 22, 58))):
            pygame.draw.circle(surf, c, (int(self.x), int(self.y)), max(1, int(R * r)))
        for arm in range(5):
            pts = []
            for k in range(22):
                u = k / 21
                a = arm * math.tau / 5 + self.t * 5.5 + u * 4.4
                pts.append((self.x + math.cos(a) * R * (1 - u * 0.93), self.y + math.sin(a) * R * (1 - u * 0.93)))
            pygame.draw.lines(surf, (120, 224, 238), False, pts, 6)
            pygame.draw.lines(surf, (232, 255, 255), False, pts[4:16], 2)
        for k in range(12):
            a = self.t * 6 + k * 2.4
            q = R * (1 - ((self.t * 0.5 + k * 0.083) % 1))
            pygame.draw.circle(surf, WHITE, (int(self.x + math.cos(a) * q), int(self.y + math.sin(a) * q)), 4)
        surf.set_clip(clip)


# ================================================================ triggering + cut-in
READY = {"ROAM", "SING", "EATING", "WEEDING", "STUDY"}


def step_supers(world, teams, dt):
    """Charge bars; fire a super when one is full. Returns True if a cut-in just started."""
    if world.get("demo"):
        return
    if world.get("super"):
        return
    for t in teams:
        t.meter = min(100.0, t.meter + 1.1 * dt)
    for t in random.sample(teams, len(teams)):
        cls = SUPERS.get(t.info["key"])
        if t.meter < 100 or cls is None:
            continue
        cand = [f for f in t.fighters if f.core and f.alive and not f.in_air and not f.grabbed_by and f.stun_timer <= 0 and f.state in READY]
        if t.info["key"] == "DUO" and any(f.grabbed_by for f in t.fighters):
            continue
        if not cand:
            continue
        launch(world, t, cand[0], cls)
        return


def launch(world, team, caster, cls):
    team.meter = 0.0
    team.stats["supers"] += 1
    s = cls(team, caster)
    world["super"] = s
    world["cutin"] = {"t": 0.0, "s": s, "bg": None}
    cam = world.get("cam")
    if cam:
        cam.focus(caster.x, caster.y, 1.18, 0.3)
    SFX_SUPER.play()
    say(world, f"{name_of(caster)}: {cls.title}!!", caster.color)


def step_cutin(world, dt, foes):
    c = world["cutin"]
    c["t"] += dt
    if c["t"] >= CUTIN:
        world["cutin"] = None
        c["s"].start(foes, world)
        world["hazards"].insert(0, c["s"])
        SFX_BOOM.play()
        world["shake"] = max(world["shake"], 9)
        if world.get("cam"):
            world["cam"].flash = 0.18


def draw_cutin(surf, world):
    c = world["cutin"]
    t, s = c["t"], c["s"]
    o = s.owner
    col = tuple(o.color[:3])
    dark = tuple(int(v * 0.42) for v in col)
    k_in = min(1.0, t / 0.18)
    k_out = min(1.0, max(0.0, CUTIN - t) / 0.16)
    k = 1 - (1 - min(k_in, k_out)) ** 3
    shade = pygame.Surface((WIDTH, HEIGHT))
    shade.set_alpha(int(170 * k))
    surf.blit(shade, (0, 0))
    cy, h = FULL.centery - 10, int(270 * k)
    if h < 8:
        return
    skew = 54
    top = [(0, cy - h // 2 + skew), (WIDTH, cy - h // 2 - skew)]
    bot = [(WIDTH, cy + h // 2 - skew), (0, cy + h // 2 + skew)]
    poly = top + bot
    y0 = min(p[1] for p in poly)
    band = pygame.Surface((WIDTH, h + skew * 2), pygame.SRCALPHA)
    loc = [(x, y - y0) for x, y in poly]
    pygame.draw.polygon(band, col, loc)
    for i in range(26):    # speed lines streaking past
        yy = (i * 61) % (h + skew * 2)
        ln = 90 + (i * 83) % 200
        x = WIDTH + 200 - ((t * 2300 + i * 211) % (WIDTH + 520))
        pygame.draw.line(band, tuple(int(v + (255 - v) * (0.35 + 0.35 * (i % 2))) for v in col), (x, yy), (x + ln, yy - ln * 0.2), 2 + i % 4)
    pygame.draw.polygon(band, dark, [(0, loc[0][1]), (WIDTH * 0.0, loc[3][1]), (WIDTH * 0.16, loc[3][1]), (WIDTH * 0.42, loc[0][1] - 40)])
    m = pygame.Surface(band.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(m, (255, 255, 255, 255), loc)
    band.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    surf.blit(band, (0, y0))
    for a, b in ((top, 1), (bot, -1)):
        pygame.draw.line(surf, WHITE, a[0], a[1], 7)
        pygame.draw.line(surf, (255, 222, 110), (a[0][0], a[0][1] - 9 * b), (a[1][0], a[1][1] - 9 * b), 4)
    # portrait slides in and keeps drifting
    slide = (1 - (1 - k_in) ** 3)
    px = -160 + 296 * slide + t * 16
    if k_out < 1:
        px += (1 - k_out) * 500
    types = [f.type for f in s.team.fighters if f.core][:2] if s.team.info["key"] == "DUO" else [o.type]
    for i, ty in enumerate(reversed(types)):
        j = len(types) - 1 - i
        _sprite(surf, ty, px + j * 78, cy + 18 - j * 34, 108 if len(types) == 1 else 82, 255, math.sin(t * 9) * 3)
    if "txt" not in c:
        c["txt"] = pygame.transform.rotozoom(outlined(s.title, fit_font(s.title, 258, 46, 18), WHITE, (44, 30, 58), 5), 11, 1)
        c["sub"] = pygame.transform.rotozoom(outlined(s.tag, fit_font(s.tag, 240, 19, 11), (255, 234, 150), (44, 30, 58), 3), 11, 1)
        c["lab"] = pygame.transform.rotozoom(outlined("SUPER!", get_font(26), (255, 214, 90), (44, 30, 58), 4), 11, 1)
    tx = WIDTH + 260 - (260 + WIDTH - 402) * min(1.0, max(0.0, t - 0.08) / 0.2) - t * 10
    if k_out == 1.0:
        surf.blit(c["lab"], c["lab"].get_rect(center=(tx - 40, cy - 66)))
        surf.blit(c["txt"], c["txt"].get_rect(center=(tx, cy - 22)))
        surf.blit(c["sub"], c["sub"].get_rect(center=(tx + 14, cy + 36)))
