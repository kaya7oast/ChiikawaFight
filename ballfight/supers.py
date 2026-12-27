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
from .juice import RAINBOW, HitSpark, Waterspout, whirl_frames, Shock, Trail, glow, name_of, outlined, say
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
        self.t, self.alive, self.held, self.caught = 0.0, True, [], []

    # -- control helpers
    def hold(self, *fighters, armor=0.35, hidden=False):
        """Take over these balls: their own AI is paused until the super ends."""
        for f in fighters:
            f.update = lambda *a, **k: None
            f.armor, f.hidden = armor, hidden
            f.stun_timer = 0.0
            f.kb_vx = f.kb_vy = 0.0
            self.held.append(f)

    def catch(self, foes):
        """Freeze these foes so the super can carry them around (they still take normal damage)."""
        for e in foes:
            if e.alive and e.core and not e.in_air and not e.grabbed_by and not e.hidden and "update" not in e.__dict__:
                e.update = lambda *a, **k: None
                e.kb_vx = e.kb_vy = 0.0
                self.caught.append(e)

    def release(self, world):
        for e in self.caught:
            e.__dict__.pop("update", None)
            e.clamp_to_walls()
        self.caught = []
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


GIFT_COLS = [((255, 138, 160), (255, 244, 190)), ((130, 190, 250), (255, 255, 255)), ((255, 206, 96), (236, 96, 112)),
             ((166, 216, 140), (255, 250, 230)), ((196, 160, 246), (255, 224, 120))]


def draw_gift(surf, x, y, s, k, rot=0.0):
    box, rib = GIFT_COLS[k % 5]
    g = pygame.Surface((s + 8, s + 14), pygame.SRCALPHA)
    r = pygame.Rect(4, 12, s, s)
    pygame.draw.rect(g, box, r, border_radius=4)
    pygame.draw.rect(g, rib, (r.centerx - 3, r.y, 6, s))
    pygame.draw.rect(g, rib, (r.x, r.centery - 3, s, 6))
    pygame.draw.rect(g, (74, 54, 84), r, 2, border_radius=4)
    for d in (-1, 1):
        pygame.draw.ellipse(g, rib, (r.centerx - 5 + d * 6, 3, 11, 10))
        pygame.draw.ellipse(g, (74, 54, 84), (r.centerx - 5 + d * 6, 3, 11, 10), 2)
    if rot:
        g = pygame.transform.rotate(g, rot)
    surf.blit(g, g.get_rect(center=(int(x), int(y))))


def draw_bubble(surf, x, y, text, size=22, wob=0.0, drop=60):
    t = fit_font(text, 210, size, 12).render(text, True, (62, 48, 80))
    r = t.get_rect().inflate(26, 16)
    r.center = (int(x), int(y))
    up = y < FULL.top + 30        # no room above: hang it underneath instead
    if up:
        r.centery = int(y + 2 * drop)
    r.clamp_ip(FULL.inflate(-12, -12))
    tip = (int(x), r.top - 14 if up else r.bottom + 14)
    for c, g in (((62, 48, 80), 3), (WHITE, 0)):
        pygame.draw.polygon(surf, c, [(r.centerx - 11 - g, r.centery), (r.centerx + 11 + g, r.centery), (tip[0], tip[1] + (-g if up else g))])
        pygame.draw.rect(surf, c, r.inflate(g * 2, g * 2), border_radius=16)
    surf.blit(t, t.get_rect(center=(r.centerx, r.centery + int(math.sin(wob) * 2))))


@super_move("MOMONGA", "PRAISE ME PARADE", "bring me presents. now.")
class MomongaSuper(Super):
    """
    1. PRAISE ME!  Every foe is charmed into a fan (heart eyes, no attacking).
    2. PARADE      Fans hop behind him in a line and hand over presents. Each one drains HP + SUPER from them
                   and heals him, and his tower of gifts gets taller.
    3. NOT ENOUGH! He throws a tantrum and hurls the whole tower back. More gifts = more damage.
    """
    dur, dim = 5.6, 0.45
    WALK, RAGE = 0.75, 3.75

    def start(self, enemies, world):
        o = self.owner
        self.hold(o, armor=0.3)
        self.fans = [e for e in enemies if e.core and e.alive and not e.in_air and not e.grabbed_by and not e.hidden]
        for e in self.fans:
            e.update = lambda *a, **k: None
            e.kb_vx = e.kb_vy = 0.0
        self.path = [(o.x, o.y)]
        self.fly, self.stack, self.thrown = [], [], []
        self.cd, self.gave, self.raged = 0.5, 0, False
        self.a0 = math.atan2((o.y - ARENA_RECT.centery) / 1.1, o.x - ARENA_RECT.centerx)
        self.base = (o.x, o.y)
        play_voice("momonga_silly", "momonga_ushya", cooldown=0)
        say(world, "Momonga demands praise. Everyone, line up!", (190, 228, 255))

    def release(self, world):
        for e in getattr(self, "fans", ()):
            e.__dict__.pop("update", None)
            e.clamp_to_walls()
        super().release(world)

    def tick(self, dt, live, world):
        o = self.owner
        fans = [e for e in self.fans if e.alive]
        if self.t > self.WALK and self.t < self.RAGE:       # strut around the arena
            p = self.t - self.WALK
            a = self.a0 + p * 1.75
            tx, ty = ARENA_RECT.centerx + math.cos(a) * 150, ARENA_RECT.centery + math.sin(a) * 165
            k = min(1.0, p / 0.7)
            o.x, o.y = self.base[0] + (tx - self.base[0]) * k, self.base[1] + (ty - self.base[1]) * k
            if math.hypot(o.x - self.path[-1][0], o.y - self.path[-1][1]) > 4:
                self.path.append((o.x, o.y))
            for i, e in enumerate(fans):                    # conga line
                back = len(self.path) - 1 - int((84 + i * 66) / 4.8)
                gx, gy = self.path[max(0, back)]
                d = math.hypot(gx - e.x, gy - e.y) or 1
                s = min(d, 430 * dt)
                e.x += (gx - e.x) / d * s
                e.y += (gy - e.y) / d * s
                e.clamp_to_walls()
            self.cd -= dt
            if self.cd <= 0 and fans and self.t < self.RAGE - 0.45:
                self.cd = 0.27
                e = fans[self.gave % len(fans)]
                self.gave += 1
                self.fly.append([e.x, e.y, 0.0, self.gave % 5])
                self.hit(e, 3.0, world)
                e.squash = 0.2
                if e.team_ref:
                    e.team_ref.meter = max(0.0, e.team_ref.meter - 4)
                o.hp = min(o.max_hp, o.hp + 2)
        for g in self.fly:
            g[2] += dt / 0.4
            if g[2] >= 1:
                self.stack.append(g[3])
                o.squash = 0.12
                SFX_COIN.play()
        self.fly = [g for g in self.fly if g[2] < 1]
        if self.t >= self.RAGE and not self.raged:          # tantrum
            self.raged = True
            play_voice("momonga_scream", cooldown=0)
            world["shake"] = max(world["shake"], 8)
            self.cd = 0.55
        if self.raged:
            self.cd -= dt
            if self.cd <= 0 and self.stack:
                self.cd = max(0.05, 0.75 / max(6, self.gave))
                e = fans[len(self.thrown) % len(fans)] if fans else random.choice(live)
                self.thrown.append([o.x, o.y - 40 - len(self.stack) * 15, e, 0.0, self.stack.pop(), random.uniform(-300, 300)])
                SFX_WHOOSH.play()
                o.squash = 0.14
        for g in self.thrown:
            g[3] += dt / 0.26
            if g[3] >= 1 and g[2] is not None:
                e, g[2] = g[2], None
                d = math.hypot(e.x - o.x, e.y - o.y) or 1
                self.hit(e, 4.5, world, (e.x - o.x) / d * 190, (e.y - o.y) / d * 190)
        self.thrown = [g for g in self.thrown if g[3] < 1]
        if self.raged and not self.stack and not self.thrown and not self.fly and self.t < self.dur - 0.12:
            self.t = self.dur - 0.12                        # nothing left to throw: wrap up

    def finish(self, live, world):
        o = self.owner
        if o.alive:
            SFX_CHEER.play()
            for e in self.fans:
                if e.alive:
                    boom(world, e.x, e.y, 110, (120, 200, 255), 12)
                    d = math.hypot(e.x - o.x, e.y - o.y) or 1
                    self.hit(e, 9, world, (e.x - o.x) / d * 1150, (e.y - o.y) / d * 1150, 2.0)

    def draw(self, surf):
        o, t = self.owner, self.t
        for i, e in enumerate(self.fans):                   # lovestruck fans
            if e.alive and not self.raged:
                for k in range(2):
                    u = (t * 0.9 + k * 0.5 + i * 0.3) % 1
                    heart(surf, e.x + math.sin(u * 6 + k * 3) * 14, e.y - e.radius - 6 - u * 34, 9 * (1 - u * 0.5), (255, 110, 150))
        if t < self.WALK:
            k = t / self.WALK
            clip = surf.get_clip()
            surf.set_clip(FULL)
            for i in range(3):
                r = int((k * 1.3 - i * 0.18) * 420)
                if r > 10:
                    pygame.draw.circle(surf, (255, 170, 200), (int(o.x), int(o.y)), r, 5)
            surf.set_clip(clip)
        hop = abs(math.sin(t * 9)) * (13 if not self.raged else 5)
        shake = math.sin(t * 60) * 4 if self.raged else 0
        y0 = o.y - hop
        _sprite(surf, o.type, o.x + shake, y0, o.radius * 1.2, 255, math.sin(t * 9) * 9)
        for i, g in enumerate(self.stack):                  # wobbling tower
            wob = math.sin(t * 5 + i * 0.35) * (1.0 + i * 0.9)
            draw_gift(surf, o.x + shake + wob, y0 - o.radius * 1.2 - 8 - i * 17, 20, g)
        for x, y, u, g in self.fly:
            ty = y0 - o.radius - 20 - len(self.stack) * 17
            draw_gift(surf, x + (o.x - x) * u, y + (ty - y) * u - math.sin(u * math.pi) * 60, 20, g, u * 360)
        for x, y, e, u, g, sp in self.thrown:
            if e is not None:
                draw_gift(surf, x + (e.x - x) * u, y + (e.y - y) * u - math.sin(u * math.pi) * 30, 24, g, u * sp)
        top = y0 - o.radius - 48 - len(self.stack) * 17
        if t < self.WALK + 0.5:
            draw_bubble(surf, o.x, top, "PRAISE ME!!", 25, t * 14)
        elif self.raged:
            draw_bubble(surf, o.x, top, "NOT ENOUGH!!!", 25, t * 30)
        elif int(t * 1.4) % 2 == 0:
            draw_bubble(surf, o.x, top, ("more!", "I'm the cutest, right?")[int(t * 0.7) % 2], 17, t * 10)


def heart(surf, x, y, r, col):
    q = max(2, int(r))
    for d in (-1, 1):
        pygame.draw.circle(surf, col, (int(x + d * q * 0.5), int(y)), int(q * 0.62) + 1)
    pygame.draw.polygon(surf, col, [(x - q * 1.05, y + q * 0.2), (x + q * 1.05, y + q * 0.2), (x, y + q * 1.35)])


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
    """Opens a whirlpool: foes spiral down it, spinning and sinking, then a waterspout spits them out."""
    dur, dim, under = 4.0, 0.55, True
    R = 222.0

    def start(self, enemies, world):
        e = self.near([x for x in enemies if x.alive] or [self.owner])
        self.x = max(ARENA_RECT.left + 190, min(ARENA_RECT.right - 190, (e.x + ARENA_RECT.centerx) / 2))
        self.y = max(ARENA_RECT.top + 170, min(ARENA_RECT.bottom - 170, (e.y + ARENA_RECT.centery) / 2))
        self.cd = 0.5
        self.flot = [[random.uniform(0, math.tau), random.uniform(0.35, 1.0), random.uniform(3, 7)] for _ in range(26)]
        whirl_frames()
        SFX_SPLASH.play()

    def tick(self, dt, live, world):
        self.cd -= dt
        pull = min(1.0, self.t / 0.6)
        for q in self.flot:
            q[0] += (2.2 + 3.4 * (1 - q[1])) * dt
            q[1] -= 0.24 * dt
            if q[1] < 0.12:
                q[1] = 1.0
        for e in live:
            if e.in_air or e.grabbed_by:
                continue
            dx, dy = e.x - self.x, (e.y - self.y) / 0.7
            d = math.hypot(dx, dy) or 1
            near = max(0.0, 1 - d / 330)
            a = math.atan2(dy, dx) + (1.3 + 3.6 * near) * pull * dt
            d2 = max(26.0, d - (75 + 80 * near) * pull * dt)
            e.x, e.y = self.x + math.cos(a) * d2, self.y + math.sin(a) * d2 * 0.7
            e.clamp_to_walls()
            if d < self.R:
                e.spin = getattr(e, "spin", 0.0) - (160 + 620 * near) * dt
                e.spin_sink = 0.34 * max(0.0, 1 - d / 130)
                e.spin_at = world["time"]
                if self.cd <= 0:
                    self.hit(e, 3 + 4 * (1 - d / self.R), world)
        if self.cd <= 0:
            self.cd = 0.4
        if int(self.t * 1.3) != int((self.t - dt) * 1.3):
            SFX_WHOOSH.play()

    def finish(self, live, world):
        SFX_SPLASH.play()
        SFX_BOOM.play()
        world["shake"] = max(world["shake"], 15)
        world["effects_top"].append(Waterspout(self.x, self.y))
        for e in live:
            dx, dy = e.x - self.x, e.y - self.y
            d = math.hypot(dx, dy)
            if d < 200:
                a = math.atan2(dy, dx) if d > 30 else random.uniform(0, math.tau)
                self.hit(e, 18, world, math.cos(a) * 1250, math.sin(a) * 1250, 1.5)

    def draw(self, surf):
        fr = whirl_frames()
        grow = min(1.0, self.t / 0.55)
        grow = 1 - (1 - grow) ** 3
        close = max(0.0, (self.t - self.dur + 0.18) / 0.18)
        k = grow * (1 - 0.5 * min(1, close))
        clip = surf.get_clip()
        surf.set_clip(FULL.inflate(-6, -6))
        if fr:
            img = fr[int(self.t * 30) % 24]
            if k < 0.99:
                img = pygame.transform.scale(img, (max(2, int(img.get_width() * k)), max(2, int(img.get_height() * k))))
            surf.blit(img, (int(self.x - img.get_width() / 2), int(self.y - img.get_height() * 0.44)))
        for a, q, r in self.flot:      # foam and droplets riding the current
            rr = self.R * q * k
            sink = 60 * math.exp(-rr / 46.0)
            x, y = self.x + math.cos(a) * rr, self.y + math.sin(a) * rr * 0.7 + sink
            hop = abs(math.sin(a * 3 + q * 9)) * 9 * q
            pygame.draw.circle(surf, (52, 142, 200), (int(x), int(y - hop)), int(r * q) + 2)
            pygame.draw.circle(surf, (240, 254, 255), (int(x), int(y - hop)), int(r * q) + 1)
        surf.set_clip(clip)


@super_move("PAJAMA", "MIDNIGHT CONCERT", "one, two, one two three four!")
class PajamaSuper(Super):
    """The arena becomes a dance floor. On every beat the lit tiles go off."""
    dur, dim, BEAT, N = 5.4, 0.72, 0.42, 5

    def start(self, enemies, world):
        self.band = [f for f in self.team.fighters if f.alive]
        self.from_ = [(f.x, f.y) for f in self.band]
        self.hold(*self.band, armor=0.4)
        self.b, self.lit, self.next, self.pop = 0, set(), self.pattern(0), 0.0
        self.notes = []
        play_voice("pajama_party", cooldown=0)
        say(world, "The Pajama Party takes the stage!", (255, 200, 226))

    def pattern(self, k):
        n = self.N
        return [{(i, j) for i in range(n) for j in range(n) if (i + j) % 2 == 0}, {(i, j) for i in range(n) for j in range(n) if (i + j) % 2},
                {(i, j) for i in range(n) for j in range(n) if i % 2 == 0}, {(i, j) for i in range(n) for j in range(n) if j % 2 == 1},
                {(i, j) for i in range(n) for j in range(n) if i in (0, n - 1) or j in (0, n - 1) or (i, j) == (2, 2)}][k % 5]

    def tile(self, i, j):
        w, h = ARENA_RECT.width / self.N, ARENA_RECT.height / self.N
        return pygame.Rect(int(ARENA_RECT.left + i * w) + 4, int(ARENA_RECT.top + j * h) + 4, int(w) - 8, int(h) - 8)

    def tick(self, dt, live, world):
        k = min(1.0, self.t / 0.5)
        band = [f for f in self.band if f.alive]
        for i, f in enumerate(band):
            sx, sy = self.from_[self.band.index(f)]
            tx = ARENA_RECT.centerx + (i - (len(band) - 1) / 2) * 66
            f.x, f.y = sx + (tx - sx) * k, sy + (ARENA_RECT.top + 62 - sy) * k
        self.pop = max(0.0, self.pop - dt)
        b = int((self.t - 0.5) / self.BEAT) if self.t > 0.5 else 0
        if b > self.b:
            self.b = b
            self.lit, self.next, self.pop = self.next, self.pattern(b), 0.22
            SFX_BOUNCE.play()
            SFX_BOING.play()
            world["shake"] = max(world["shake"], 4)
            for e in live:
                if any(self.tile(i, j).inflate(8, 8).collidepoint(e.x, e.y) for i, j in self.lit):
                    if self.hit(e, 8, world):
                        e.squash = 0.25
            for f in band:
                self.notes.append([f.x, f.y + 20, random.uniform(-60, 60), random.uniform(90, 190), random.choice(RAINBOW), random.uniform(0, 6)])
        for q in self.notes:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
        self.notes = [q for q in self.notes if q[1] < ARENA_RECT.bottom - 10]

    def finish(self, live, world):
        if any(f.alive for f in self.band):
            SFX_CHEER.play()
            for e in live:
                boom(world, e.x, e.y, 110, (255, 170, 210), 12)
                self.hit(e, 13, world, random.uniform(-900, 900), random.uniform(-200, 900), 1.0)

    def draw(self, surf):
        from .fighters.pajama import draw_note
        up = min(1.0, self.t / 0.4)
        for i in range(self.N):
            for j in range(self.N):
                r = self.tile(i, j)
                col = RAINBOW[(i * 2 + j + self.b) % 6]
                if (i, j) in self.lit and self.pop > 0:
                    pygame.draw.rect(surf, tuple(int(c + (255 - c) * self.pop * 3) for c in col), r.inflate(6, 6), border_radius=14)
                elif (i, j) in self.next and self.t > 0.5:      # about to go off
                    u = ((self.t - 0.5) / self.BEAT) % 1
                    pygame.draw.rect(surf, tuple(int(c * (0.22 + 0.4 * u)) for c in col), r, border_radius=12)
                    pygame.draw.rect(surf, col, r, 3, border_radius=12)
                else:
                    pygame.draw.rect(surf, tuple(int(c * 0.13 * up) + 22 for c in col), r, border_radius=12)
        for k, f in enumerate(self.band):                       # sweeping spotlights
            if f.alive:
                a = math.sin(self.t * 2.2 + k) * 0.35
                bx, by = f.x + math.sin(a) * 470, f.y + 470
                cone = pygame.Surface((WIDTH, HEIGHT // 2 + 60))
                c = RAINBOW[(k * 2) % 6]
                pygame.draw.polygon(cone, tuple(int(v * 0.17) for v in c), [(f.x - 8, 0), (f.x + 8, 0), (bx + 60, by - f.y), (bx - 60, by - f.y)])
                clip = surf.get_clip()
                surf.set_clip(FULL)
                surf.blit(cone, (0, int(f.y)), special_flags=pygame.BLEND_RGB_ADD)
                surf.set_clip(clip)
        for x, y, vx, vy, c, ph in self.notes:
            draw_note(surf, x, y, c, 0.9, self.t * 6 + ph)

    under = True

    def draw_band(self, surf):
        for i, f in enumerate(self.band):
            if f.alive:
                ph = self.t / self.BEAT * math.pi
                _sprite(surf, f.type, f.x + math.sin(ph) * 9, f.y - abs(math.sin(ph + i * 0.4)) * 20, 31, 255, math.sin(ph) * 14)


@super_move("GOBLIN", "SMASH AND GRAB", "everything not nailed down")
class GoblinSuper(Super):
    """Lights out. They run through the foe again and again, pocketing HP, then drop the loot sack on it."""
    dur, dim = 4.0, 0.82

    def start(self, enemies, world):
        self.g = [f for f in self.team.fighters if f.alive]
        self.hold(*self.g, armor=0.25)
        self.run = {f: [0.0, 0.0, 0.0, set()] for f in self.g}     # dir x, dir y, time left, hit this pass
        self.loot, self.drop = 0, None

    def tick(self, dt, live, world):
        g = [f for f in self.g if f.alive]
        if self.t < 2.9:
            for i, f in enumerate(g):
                q = self.run[f]
                q[2] -= dt
                if q[2] <= 0:
                    e = random.choice(live)
                    a = math.atan2(e.y - f.y, e.x - f.x) + random.uniform(-0.12, 0.12)
                    q[:] = [math.cos(a), math.sin(a), random.uniform(0.34, 0.46), set()]
                    SFX_WHOOSH.play()
                f.x += q[0] * 820 * dt
                f.y += q[1] * 820 * dt
                f.clamp_to_walls()
                for e in live:
                    if e not in q[3] and math.hypot(e.x - f.x, e.y - f.y) < e.radius + f.radius:
                        q[3].add(e)
                        if self.hit(e, 2.6, world):
                            self.loot += 1
                            SFX_COIN.play()
                            f.hp = min(f.max_hp, f.hp + 1.0)
                            if e.team_ref:
                                e.team_ref.meter = max(0.0, e.team_ref.meter - 2)
        else:
            if self.drop is None:
                self.drop = self.near(live)
                SFX_WARN.play()
            e = self.drop
            for i, f in enumerate(g):
                a = i * math.tau / len(g) + self.t * 3
                f.x += (e.x + math.cos(a) * 96 - f.x) * min(1, dt * 9)
                f.y += (e.y + math.sin(a) * 96 - f.y) * min(1, dt * 9)
                f.clamp_to_walls()
            e.stun_timer = max(e.stun_timer, 0.1)

    def finish(self, live, world):
        e = self.drop
        if e is not None and self.owner.alive:
            boom(world, e.x, e.y, 170, (255, 214, 110), 17)
            for o in live:
                if math.hypot(o.x - e.x, o.y - e.y) < 95 + o.radius:
                    self.hit(o, 14 + min(16, self.loot * 0.8), world, random.uniform(-800, 800), random.uniform(-800, 800), 1.5)

    def draw(self, surf):
        from .fighters.goblin import draw_sack
        for f in self.g:
            if f.alive:
                q = self.run[f]
                if self.t < 2.9:
                    for k in range(1, 5):
                        glow(surf, f.x - q[0] * k * 20, f.y - q[1] * k * 20, 34 - k * 4, (150, 230, 120), 0.8 - k * 0.15)
                _sprite(surf, f.type, f.x, f.y - abs(math.sin(self.t * 18)) * 6, f.radius)
                draw_sack(surf, f.x + 15, f.y - 16, 1.0)
        if self.drop is not None:
            u = min(1.0, (self.t - 2.9) / 1.1)
            e, s = self.drop, 2.2 + min(3.2, self.loot * 0.16)
            pygame.draw.circle(surf, (255, 120, 110), (int(e.x), int(e.y)), 95, 3)
            draw_sack(surf, e.x, max(FULL.top + 40, e.y - 260 * (1 - u ** 3)), s)


@super_move("BLACK_STAR", "CAREFUL WHAT YOU WISH FOR", "granted.")
class BlackStarSuper(Super):
    """Comets rain while something enormous falls, slowly, onto the whole arena. It costs him 12 HP too."""
    dur, dim = 4.3, 0.86

    def start(self, enemies, world):
        self.hold(self.owner, armor=0.3)
        self.cd = 0.4
        self.sx, self.sy = self.owner.x, self.owner.y

    def tick(self, dt, live, world):
        from .fighters.black_star import Comet
        o, k = self.owner, min(1.0, self.t / 0.6)
        o.x, o.y = self.sx + (ARENA_RECT.centerx - self.sx) * k, self.sy + (ARENA_RECT.bottom - 80 - self.sy) * k
        self.cd -= dt
        if self.cd <= 0 and self.t < 3.2:
            self.cd = 0.24
            e = random.choice(live)
            world["projectiles"].append(Comet(o, e.x + random.uniform(-85, 85), e.y + random.uniform(-85, 85), 0, 6.0, False, 34))
        if self.t > 2.6:
            world["shake"] = max(world["shake"], (self.t - 2.6) * 5)

    def finish(self, live, world):
        o = self.owner
        if not o.alive:
            return
        cam = world.get("cam")
        if cam:
            cam.flash, cam.flash_col = 0.35, (220, 190, 255)
            cam.hitstop(0.12)
        c = ARENA_RECT.center
        boom(world, c[0], c[1], 330, (200, 160, 255), 22)
        for e in live:
            d = math.hypot(e.x - c[0], e.y - c[1]) or 1
            self.hit(e, 24 + 10 * max(0, 1 - d / 330), world, (e.x - c[0]) / d * 900, (e.y - c[1]) / d * 900, 1.5)
        o.hp = max(1.0, o.hp - 12)
        world["popups"].append(FloatingPopup(o.x, o.y - 56, "THE PRICE... -12", (190, 110, 150), WHITE, 20, 1.2))

    def draw(self, surf):
        clip = surf.get_clip()
        surf.set_clip(FULL)
        u = self.t / self.dur
        x, y = FULL.centerx + (1 - u) * 130, FULL.top - 150 + (FULL.height * 0.5 + 150) * u ** 2.6
        r = 50 + 150 * u ** 2
        for i in range(9, 0, -1):
            glow(surf, x + i * 15 * (1 - u * 0.6), y - i * 30, r * (1.5 - i * 0.1), (112, 66, 190), 0.55)
        glow(surf, x, y, r * 2, (150, 90, 230), 0.9)
        big = get_avatar("STAR_ANGRY", 300)
        if big:
            w = int(r * 2.5)
            img = pygame.transform.scale(big, (w, int(w * big.get_height() / big.get_width())))
            img = pygame.transform.rotate(img, math.sin(self.t * 22) * 4 * u)
            surf.blit(img, img.get_rect(center=(int(x), int(y))))
        else:
            for q, c in ((1.05, (214, 176, 255)), (0.9, (74, 44, 128)), (0.7, (30, 16, 62))):
                pygame.draw.circle(surf, c, (int(x), int(y)), int(r * q))
        surf.set_clip(clip)
        o = self.owner
        glow(surf, o.x, o.y, 90, (170, 120, 255), 0.8)
        _sprite(surf, o.type, o.x, o.y - 8 + math.sin(self.t * 5) * 6, o.radius * 1.2, 255, math.sin(self.t * 3) * 12)


@super_move("ODE", "JUGGLING ACT", "he just wants to play")
class OdeSuper(Super):
    """Grows huge, scoops the foes up and juggles them, then dunks the lot."""
    dur, dim, CATCH = 5.2, 0.5, 0.62

    def start(self, enemies, world):
        o = self.owner
        self.hold(o, armor=0.25)
        self.catch(enemies)
        self.sx, self.sy = o.x, o.y
        self.pos0 = {e: (e.x, e.y) for e in self.caught}
        self.last = {e: 0 for e in self.caught}
        self.k, self.dunk = 1.0, False
        say(world, "Ode found some new toys!", (206, 230, 210))

    def hand(self, side):
        return self.owner.x + side * 96, self.owner.y + 6

    def tick(self, dt, live, world):
        o = self.owner
        u = min(1.0, self.t / 0.7)
        self.k = 1 + 1.0 * u
        o.x, o.y = self.sx + (ARENA_RECT.centerx - self.sx) * u, self.sy + (ARENA_RECT.bottom - 120 - self.sy) * u
        for i, e in enumerate(self.caught):
            if not e.alive:
                continue
            side = 1 if i % 2 else -1
            hx, hy = self.hand(side)
            if self.t < 0.8:
                q = self.t / 0.8
                x0, y0 = self.pos0[e]
                e.x, e.y = x0 + (hx - x0) * q, y0 + (hy - y0) * q - math.sin(q * math.pi) * 60
            elif self.t < 4.2:
                p = (self.t - 0.8) / self.CATCH + i * 0.37
                n, f = int(p), p % 1
                s = side if n % 2 == 0 else -side
                ax, bx = self.hand(s)[0], self.hand(-s)[0]
                e.x, e.y = ax + (bx - ax) * f, hy - math.sin(f * math.pi) * (225 + 30 * (i % 3))
                e.spin = getattr(e, "spin", 0.0) + 560 * dt
                e.spin_sink, e.spin_at = 0.0, world["time"]
                if n > self.last[e]:
                    self.last[e] = n
                    self.hit(e, 5.5 / max(1.0, len(self.caught) ** 0.4), world)
                    o.squash = 0.16
                    SFX_BOING.play()
            else:
                q = min(1.0, (self.t - 4.2) / 0.95)
                e.x += (ARENA_RECT.centerx + (i - (len(self.caught) - 1) / 2) * 30 - e.x) * min(1, dt * 8)
                e.y += ((ARENA_RECT.top + 80) - e.y) * min(1, dt * 7) if q < 0.7 else 0
                if q >= 0.7:
                    e.y += (ARENA_RECT.bottom - 110 - (ARENA_RECT.top + 80)) * dt / 0.28
            e.clamp_to_walls()

    def finish(self, live, world):
        o = self.owner
        if o.alive and self.caught:
            x, y = ARENA_RECT.centerx, ARENA_RECT.bottom - 90
            boom(world, x, y, 230, (232, 216, 186), 20)
            for e in self.caught:
                if e.alive:
                    self.hit(e, 24 / max(1.0, len(self.caught) ** 0.4), world, random.uniform(-900, 900), -random.uniform(500, 1000), 2.0)

    under = True

    def draw(self, surf):
        o = self.owner
        r = o.radius * self.k
        pygame.draw.ellipse(surf, (22, 16, 36), (o.x - r, o.y + r * 0.7, r * 2, r * 0.5))
        _sprite(surf, o.type, o.x, o.y + math.sin(self.t * 5) * 4, r, 255, math.sin(self.t * 5) * 5)


@super_move("WITCH", "VOODOO DOLL", "whatever happens to the doll...")
class WitchSuper(Super):
    """A giant doll of the foe appears. She throws the doll around, and the real one gets thrown around too."""
    dur, dim, STEP = 5.0, 0.8, 0.62

    def start(self, enemies, world):
        o = self.owner
        self.hold(o, armor=0.3)
        self.catch(enemies)
        self.sx, self.sy = o.x, o.y
        self.star = self.caught[0] if self.caught else None
        self.dx, self.dy, self.tx, self.ty = ARENA_RECT.centerx, ARENA_RECT.centery, 0.0, 0.0
        self.n, self.squeeze, self.flash = 0, 0.0, 0.0
        play = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)]
        random.shuffle(play)
        self.plan = play[:5]
        say(world, "The Witch made a doll. It looks familiar...", (206, 170, 240))

    def tick(self, dt, live, world):
        from .fighters.witch import PURPLE
        o, k = self.owner, min(1.0, self.t / 0.6)
        o.x, o.y = self.sx + (ARENA_RECT.centerx - self.sx) * k, self.sy + (ARENA_RECT.bottom - 60 - self.sy) * k
        self.flash = max(0.0, self.flash - dt)
        n = int((self.t - 0.9) / self.STEP) + 1 if self.t > 0.9 else 0
        if n > self.n and n <= len(self.plan):
            self.n = n
            self.dir = self.plan[n - 1]
            self.hitdone = False
            SFX_WHOOSH.play()
        if 0 < self.n <= len(self.plan) and self.t < 0.9 + len(self.plan) * self.STEP:
            u = ((self.t - 0.9) % self.STEP) / self.STEP
            r = min(1.0, u / 0.4)
            back = max(0.0, (u - 0.6) / 0.4)
            self.tx, self.ty = self.dir[0] * 80 * r * (1 - back), self.dir[1] * 80 * r * (1 - back)
            for i, e in enumerate(self.caught):              # the real thing copies the doll, only much further
                if e.alive:
                    e.x += self.dir[0] * 1150 * dt * (u < 0.45)
                    e.y += self.dir[1] * 1150 * dt * (u < 0.45)
                    e.clamp_to_walls()
                    e.spin = getattr(e, "spin", 0) + 700 * dt * (u < 0.45)
                    e.spin_sink, e.spin_at = 0.0, world["time"]
            if u >= 0.4 and not self.hitdone:
                self.hitdone, self.flash = True, 0.14
                world["shake"] = max(world["shake"], 9)
                SFX_HEAVY.play()
                for e in self.caught:
                    if e.alive:
                        self.hit(e, 6.5 / max(1.0, len(self.caught) ** 0.4), world)
                        world["effects"].append(Shock(e.x, e.y, 64, PURPLE, 0.3))
        elif self.t >= 0.9 + len(self.plan) * self.STEP:
            self.tx = self.ty = 0.0
            self.squeeze = min(1.0, self.squeeze + dt * 1.4)

    def finish(self, live, world):
        if self.owner.alive:
            boom(world, self.dx, self.dy, 180, (190, 130, 230), 15)
            for e in self.caught:
                if e.alive:
                    boom(world, e.x, e.y, 110, (190, 130, 230), 15, False)
                    self.hit(e, 19 / max(1.0, len(self.caught) ** 0.4), world, random.uniform(-900, 900), random.uniform(-900, 900), 2.0)

    def draw(self, surf):
        x, y = self.dx + self.tx, self.dy + self.ty - 20
        grow = min(1.0, self.t / 0.6)
        for e in self.caught:                                # strings from the doll to the real ones
            if e.alive:
                pts = [(x + (e.x - x) * q / 12, y + (e.y - y) * q / 12 + math.sin(q + self.t * 10) * 7) for q in range(13)]
                pygame.draw.lines(surf, (176, 116, 222), False, pts, 2)
        glow(surf, x, y, 170 * grow, (120, 60, 170), 0.8)
        if self.star is not None:
            shown = [e for e in self.caught if e.alive] or [self.star]
            typ = shown[int(self.t / self.STEP) % len(shown)].type
            img = get_avatar(typ, 150)
            if img:
                s = grow * (1 - 0.25 * self.squeeze)
                w, h = max(2, int(img.get_width() * s * (1 - 0.35 * self.squeeze))), max(2, int(img.get_height() * s * (1 + 0.1 * self.squeeze)))
                img = pygame.transform.scale(img, (w, h))
                if self.flash > 0:
                    img.fill((120, 60, 140, 0), special_flags=pygame.BLEND_RGBA_ADD)
                surf.blit(img, img.get_rect(center=(int(x), int(y))))
                for k in range(-3, 4):                       # it is a doll: a row of big stitches
                    yy = y + k * h * 0.11
                    pygame.draw.line(surf, (92, 60, 110), (x + w * 0.24, yy - 5), (x + w * 0.36, yy + 5), 4)
                    pygame.draw.line(surf, (92, 60, 110), (x + w * 0.36, yy - 5), (x + w * 0.24, yy + 5), 4)
        o = self.owner
        _sprite(surf, o.type, o.x + math.sin(self.t * 30) * 3, o.y - abs(math.sin(self.t * 9)) * 9, o.radius * 1.25, 255, math.sin(self.t * 9) * 8)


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
    types = [f.type for f in s.team.fighters if f.core][:4] if s.team.info["key"] in ("DUO", "PAJAMA", "GOBLIN") else [o.type]
    for i, ty in enumerate(reversed(types)):
        j = len(types) - 1 - i
        if len(types) > 2:      # squads: two rows of two
            _sprite(surf, ty, px - 42 + (j % 2) * 84 + (j // 2) * 16, cy + 56 - (j // 2) * 84 - (j % 2) * 18, 58, 255, math.sin(t * 9 + j) * 5)
        else:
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
