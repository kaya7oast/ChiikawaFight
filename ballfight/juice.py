"""
Game feel: hit-stop, slow-motion, camera zoom, sprite hit sparks, glows, KO launches, confetti,
the super meter and the live commentary. Everything here is driven by hooks in fighters/base.py + sim.py.
Hit sparks: Sinestesia "Hit Animation 2" (CC0) sprite sheets in assets/fx.
"""
import math
import os
import random

import pygame

from .config import ASSET_DIR, ARENA_RECT, WIDTH, HEIGHT, WHITE
from .fonts import get_font, fit_font
from .store import SET

METER_MAX = 100.0
RAINBOW = [(255, 120, 150), (255, 180, 90), (255, 225, 110), (140, 220, 140), (120, 190, 255), (190, 150, 250)]


# ---------------------------------------------------------------- cached soft glow (use on dimmed arena)
_GLOW = {}


def glow(surf, x, y, radius, color, power=1.0):
    r = max(8, int(radius) // 8 * 8)
    lv = max(1, min(8, int(power * 8)))
    key = (r, tuple(c // 16 for c in color[:3]), lv)
    g = _GLOW.get(key)
    if g is None:
        if len(_GLOW) > 260:
            _GLOW.clear()
        small = 48
        g = pygame.Surface((small, small))
        for i in range(small // 2, 0, -1):
            k = (1 - i / (small / 2)) ** 2 * lv / 8
            pygame.draw.circle(g, tuple(int(c * k) for c in color[:3]), (small // 2, small // 2), i)
        g = pygame.transform.smoothscale(g, (r * 2, r * 2))
        _GLOW[key] = g
    surf.blit(g, (int(x) - r, int(y) - r), special_flags=pygame.BLEND_RGB_ADD)


# ---------------------------------------------------------------- sprite hit sparks
_SHEETS, _FRAMES = {}, {}


def init_fx():
    for name in ("white", "yellow"):
        p = os.path.join(ASSET_DIR, "fx", f"hit_{name}.png")
        try:
            _SHEETS[name] = pygame.image.load(p).convert_alpha()
        except Exception as e:
            print(f"[FX Warning] {p}: {e}")


_WATER = {}


def whirl_frames():
    """24 looping whirlpool frames (assets/fx/whirlpool.jpg + mask), cut up on first use."""
    if "whirl" not in _WATER:
        try:
            d = os.path.join(ASSET_DIR, "fx")
            sheet = pygame.image.load(os.path.join(d, "whirlpool.jpg")).convert()
            alpha = pygame.image.load(os.path.join(d, "whirlpool_mask.png")).convert_alpha()   # white + alpha
            w, h = alpha.get_size()
            out = []
            for i in range(24):
                f = sheet.subsurface((i % 4 * w, i // 4 * h, w, h)).convert_alpha()
                f.blit(alpha, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                out.append(f)
            _WATER["whirl"] = out
        except Exception as e:
            print(f"[FX Warning] whirlpool: {e}")
            _WATER["whirl"] = []
    return _WATER["whirl"]


def spout_frames():
    if "spout" not in _WATER:
        try:
            s = pygame.image.load(os.path.join(ASSET_DIR, "fx", "waterspout.png")).convert_alpha()
            w = s.get_width() // 12
            _WATER["spout"] = [s.subsurface((i * w, 0, w, s.get_height())) for i in range(12)]
        except Exception as e:
            print(f"[FX Warning] waterspout: {e}")
            _WATER["spout"] = []
    return _WATER["spout"]


class Waterspout:
    """The whirlpool erupts: a twisting column shoots up, holds, then collapses into spray."""
    def __init__(self, x, y, h=430):
        self.x, self.y, self.h = x, y, h
        self.t, self.dur = 0.0, 1.15
        self.life = 1.0
        self.drops = []
        for _ in range(46):
            a = random.uniform(0, math.tau)
            s = random.uniform(90, 400)
            self.drops.append([x, y - random.uniform(0, 60), math.cos(a) * s, -random.uniform(320, 900), random.uniform(3, 8), random.uniform(0, 0.4)])

    def update(self, dt):
        self.t += dt
        self.life = self.dur - self.t
        for d in self.drops:
            if self.t > d[5]:
                d[0] += d[2] * dt
                d[1] += d[3] * dt
                d[3] += 1500 * dt

    def draw(self, surf):
        fr = spout_frames()
        clip = surf.get_clip()
        surf.set_clip(ARENA_RECT)
        up = min(1.0, self.t / 0.16)
        out = max(0.0, (self.t - 0.72) / 0.43)
        if fr and out < 1:
            img = fr[int(self.t * 26) % 12]
            hh = max(4, int(self.h * (1 - (1 - up) ** 3)))
            ww = max(4, int(img.get_width() * (1.15 - 0.95 * out)))
            img = pygame.transform.scale(img, (ww, hh))
            img.set_alpha(int(255 * (1 - out)))
            surf.blit(img, img.get_rect(midbottom=(int(self.x), int(self.y) + 18)))
        for x, y, vx, vy, r, t0 in self.drops:
            if self.t > t0:
                q = max(1, int(r * (1 - 0.6 * self.t / self.dur)))
                pygame.draw.circle(surf, (70, 160, 214), (int(x), int(y)), q + 1)
                pygame.draw.circle(surf, (226, 250, 255), (int(x) - 1, int(y) - 1), max(1, q - 1))
        surf.set_clip(clip)


class HitSpark:
    def __init__(self, x, y, size=130, sheet="yellow", life=0.32):
        self.x, self.y = x, y
        self.size = max(48, int(size) // 24 * 24)
        self.sheet = sheet
        self.rot = random.randrange(8) * 45
        self.life = self.max_life = life

    def update(self, dt):
        self.life -= dt

    def draw(self, surf):
        sh = _SHEETS.get(self.sheet)
        if self.life <= 0 or sh is None:
            return
        n = 1 + min(10, int((1 - self.life / self.max_life) * 11))
        key = (self.sheet, n, self.size, self.rot)
        img = _FRAMES.get(key)
        if img is None:
            if len(_FRAMES) > 700:
                _FRAMES.clear()
            c = sh.get_width() // 4
            img = sh.subsurface(((n % 4) * c, (n // 4) * c, c, c))
            img = pygame.transform.rotate(pygame.transform.smoothscale(img, (self.size, self.size)), self.rot)
            _FRAMES[key] = img
        surf.blit(img, img.get_rect(center=(int(self.x), int(self.y))))


# ---------------------------------------------------------------- little effect classes
class Confetti:
    def __init__(self, x=None, y=None, burst=False):
        self.x = random.uniform(0, WIDTH) if x is None else x
        self.y = random.uniform(-160, -10) if y is None else y
        a = random.uniform(0, math.tau)
        s = random.uniform(120, 520) if burst else 0
        self.vx, self.vy = math.cos(a) * s, math.sin(a) * s - (220 if burst else 0)
        self.col = random.choice(RAINBOW)
        self.w, self.h = random.randint(6, 11), random.randint(8, 14)
        self.ph = random.uniform(0, 6)
        self.life = random.uniform(2.6, 4.6)

    def update(self, dt):
        self.life -= dt
        self.ph += dt * 8
        self.vx *= 1 - 1.6 * dt
        self.vy += (150 - self.vy) * 2.2 * dt
        self.x += (self.vx + math.sin(self.ph * 0.6) * 40) * dt
        self.y += self.vy * dt

    def draw(self, surf):
        h = max(2, int(self.h * abs(math.cos(self.ph))))
        pygame.draw.rect(surf, self.col, (int(self.x), int(self.y), self.w, h), border_radius=2)


class KOFly:
    """A knocked-out ball gets launched spinning out of the arena."""
    def __init__(self, f, from_x, from_y):
        self.type, self.r, self.color = f.type, f.radius, f.color
        self.x, self.y = f.x, f.y
        a = math.atan2(f.y - from_y, f.x - from_x) if (from_x, from_y) != (f.x, f.y) else random.uniform(0, math.tau)
        self.vx, self.vy = math.cos(a) * 520, math.sin(a) * 260 - 620
        self.rot, self.scale = 0.0, 1.0
        self.life = 1.6

    def update(self, dt):
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += 1150 * dt
        self.rot += 800 * dt
        self.scale = min(2.1, self.scale + 0.9 * dt)

    def draw(self, surf):
        from .assets import get_avatar
        img = get_avatar(self.type, self.r * 2)
        if img is None:
            pygame.draw.circle(surf, self.color, (int(self.x), int(self.y)), int(self.r * self.scale))
            return
        img = pygame.transform.rotozoom(img, self.rot, self.scale)
        surf.blit(img, img.get_rect(center=(int(self.x), int(self.y))))


class Shock:
    """Thick soft-edged ring + ground dust, for heavy landings."""
    def __init__(self, x, y, radius, color=WHITE, life=0.45, flat=1.0):
        self.x, self.y, self.radius, self.color, self.flat = x, y, radius, color, flat
        self.life = self.max_life = life

    def update(self, dt):
        self.life -= dt

    def draw(self, surf):
        if self.life <= 0:
            return
        p = 1 - self.life / self.max_life
        r = int(self.radius * (1 - (1 - p) ** 3))
        w = max(1, int(16 * (1 - p)))
        if r < 4:
            return
        h = max(4, int(r * 2 * self.flat))
        rect = pygame.Rect(0, 0, r * 2, h)
        rect.center = (int(self.x), int(self.y))
        pygame.draw.ellipse(surf, self.color, rect, min(w, h // 2))
        pygame.draw.ellipse(surf, WHITE, rect.inflate(-w, -w) if min(rect.size) > w * 2 else rect, max(1, w // 3))


class Trail:
    def __init__(self, img, x, y, life=0.25):
        self.img, self.x, self.y = img, x, y
        self.life = self.max_life = life

    def update(self, dt):
        self.life -= dt

    def draw(self, surf):
        if self.life > 0 and self.img:
            self.img.set_alpha(int(150 * self.life / self.max_life))
            surf.blit(self.img, self.img.get_rect(center=(int(self.x), int(self.y))))
            self.img.set_alpha(255)


class BigText:
    """Slam-in arena text (K.O.!, event names...)."""
    def __init__(self, text, color, y=None, size=58, life=1.3, sub=None):
        self.text, self.color, self.size, self.sub = text, color, size, sub
        self.y = ARENA_RECT.centery if y is None else y
        self.life = self.max_life = life
        self._img = self._subimg = None

    def update(self, dt):
        self.life -= dt

    def draw(self, surf):
        if self.life <= 0:
            return
        if self._img is None:
            self._img = outlined(self.text, fit_font(self.text, 440, self.size, 20), self.color, (45, 34, 60), 5)
            if self.sub:
                self._subimg = outlined(self.sub, fit_font(self.sub, 440, 20, 12), WHITE, (45, 34, 60), 3)
        t = self.max_life - self.life
        pop = min(1.0, t / 0.16)
        s = 1.9 - 0.9 * (1 - (1 - pop) ** 3)
        img = self._img if pop >= 1 else pygame.transform.rotozoom(self._img, (1 - pop) * 10, s)
        a = int(255 * min(1.0, self.life / 0.25))
        img.set_alpha(a)
        surf.blit(img, img.get_rect(center=(WIDTH // 2, int(self.y))))
        if self._subimg and pop >= 1:
            self._subimg.set_alpha(a)
            surf.blit(self._subimg, self._subimg.get_rect(center=(WIDTH // 2, int(self.y) + self._img.get_height() // 2 + 8)))


def outlined(text, font, color, ink, t=3):
    base = font.render(text, True, color)
    out = font.render(text, True, ink)
    s = pygame.Surface((base.get_width() + t * 2, base.get_height() + t * 2), pygame.SRCALPHA)
    for i in range(16):
        a = i * math.tau / 16
        s.blit(out, (t + round(math.cos(a) * t), t + round(math.sin(a) * t)))
    s.blit(base, (t, t))
    return s


# ---------------------------------------------------------------- time + camera (one per match, in world["cam"])
class Camera:
    def __init__(self):
        self.stop = 0.0           # hit-stop: battle frozen
        self.slow, self.slow_k = 0.0, 1.0
        self.zoom, self.zoom_to, self.hold = 1.0, 1.0, 0.0
        self.fx, self.fy = ARENA_RECT.center
        self.flash, self.flash_col = 0.0, WHITE

    def hitstop(self, t):
        self.stop = max(self.stop, t)

    def slowmo(self, t, k=0.3):
        self.slow, self.slow_k = max(self.slow, t), k

    def focus(self, x, y, zoom, hold):
        self.fx, self.fy, self.zoom_to, self.hold = x, y, zoom, hold

    def tick(self, dt):
        """Real dt in -> battle dt out."""
        self.flash = max(0.0, self.flash - dt)
        self.hold -= dt
        want = self.zoom_to if self.hold > 0 else 1.0
        self.zoom += (want - self.zoom) * min(1.0, dt * 9)
        if self.stop > 0:
            self.stop -= dt
            return 0.0
        if self.slow > 0:
            self.slow -= dt
            return dt * self.slow_k
        return dt

    def present(self, screen, frame, ox=0, oy=0):
        if self.flash > 0:
            frame.fill(tuple(int(c * min(1, self.flash / 0.25) * 0.8) for c in self.flash_col), special_flags=pygame.BLEND_RGB_ADD)
        if self.zoom > 1.015:
            w, h = int(WIDTH / self.zoom), int(HEIGHT / self.zoom)
            x = max(0, min(WIDTH - w, int(self.fx - w / 2) + ox))
            y = max(0, min(HEIGHT - h, int(self.fy - h / 2) + oy))
            pygame.transform.scale(frame.subsurface((x, y, w, h)), (WIDTH, HEIGHT), screen)
            return
        if ox or oy:
            screen.fill((40, 32, 52))
        screen.blit(frame, (ox, oy))


def name_of(f):
    from . import registry
    return registry.SPRITES.get(f.type, {}).get("name", f.type.title())


# ---------------------------------------------------------------- stealing SUPER
class StealCoins:
    """Coins fly out of the victim's SUPER bar and (if the thief keeps them) into the thief's bar."""
    def __init__(self, src, dst, n):
        self.src, self.dst, self.n = src, dst, n
        self.t, self.dur = 0.0, 0.75
        self.life = 1.0

    def update(self, dt):
        self.t += dt
        self.life = self.dur + 0.08 * self.n - self.t

    def draw(self, surf):
        for i in range(self.n):
            u = (self.t - i * 0.08) / self.dur
            if 0 < u < 1:
                k = u * u * (3 - 2 * u)
                x = self.src[0] + (self.dst[0] - self.src[0]) * k
                y = self.src[1] + (self.dst[1] - self.src[1]) * k + math.sin(u * math.pi) * 34
                w = max(2, int(7 * abs(math.cos(self.t * 9 + i))))
                pygame.draw.ellipse(surf, (150, 96, 30), (x - w - 1, y - 8, w * 2 + 2, 16))
                pygame.draw.ellipse(surf, (255, 212, 84), (x - w, y - 7, w * 2, 14))


def bars_frozen(team):
    """True while one of the team's main fighters sits in the Witch's toy box."""
    return team is not None and any(f.sealed > 0 and f.stun_timer > 0 and f.core and f.alive for f in team.fighters)


def charge(team, amount):
    """Every way of filling a SUPER bar goes through here."""
    if not bars_frozen(team):
        team.meter = min(METER_MAX, team.meter + amount)


def steal(world, victim, thief_team, amount):
    """Take up to `amount` SUPER from the victim's team. thief_team=None: it is just lost. Returns what was taken."""
    vt = victim.team_ref
    take = min(amount, vt.meter) if vt is not None else 0.0
    if take < 0.5:
        return 0.0            # nothing there: no fake "stolen" message
    now = pygame.time.get_ticks()
    old = getattr(vt, "lost", (0.0, -9999))
    vt.lost = ((old[0] if now - old[1] < 600 else 0.0) + take, now)     # the bar shows this chunk in red
    vt.meter -= take
    if thief_team is not None:
        charge(thief_team, take)
    a, b = getattr(vt, "bar_rect", None), getattr(thief_team, "bar_rect", None)
    if a and thief_team is not None and b:
        world["effects_top"].append(StealCoins((a.x + a.width * vt.meter / 100, a.centery), (b.x + b.width * thief_team.meter / 100, b.centery), 4))
        if SET["numbers"]:
            from .effects import FloatingPopup
            world["popups"].append(FloatingPopup(victim.x, victim.y - 50, f"-{int(round(take))} SUPER", (226, 140, 40), WHITE, 17, 0.8))
    return take


# ---------------------------------------------------------------- hooks
def on_damage(victim, attacker, dmg, world):
    cam = world.get("cam")
    sheet = "white" if dmg < 9 else "yellow"
    now = world.get("time", 0.0)
    if now - getattr(victim, "_spark_t", -9) > (0.22 if SET["calm"] else 0.09):
        victim._spark_t = now
        world["effects_top"].append(HitSpark(victim.x + random.uniform(-10, 10), victim.y + random.uniform(-10, 10),
                                             (92 + min(150, dmg * 4.5)) * (0.7 if SET["calm"] else 1.0), sheet))
    victim.squash = 0.22
    if cam and not world.get("demo"):
        if dmg >= 30:
            cam.hitstop(0.13)
        elif dmg >= 14:
            cam.hitstop(0.06)
    va, vt = getattr(attacker, "team_ref", None), getattr(victim, "team_ref", None)
    if va is not None and attacker is not victim:
        st = va.stats
        st["dealt"] += dmg
        st["best"] = max(st["best"], dmg)
        attacker.dealt = getattr(attacker, "dealt", 0.0) + dmg
        if not world.get("super"):
            charge(va, dmg * 0.42 * world.get("charge", 1.0))
        st["combo"] = st["combo"] + 1 if now - st["combo_t"] < 1.1 else 1
        st["combo_t"] = now
        if st["combo"] in (10, 20, 30, 40) and SET["numbers"]:      # one combo call-out at a time
            from .effects import FloatingPopup
            world["popups"] = [p for p in world["popups"] if not getattr(p, "combo", False)]
            pop = FloatingPopup(victim.x, victim.y - 62, f"{st['combo']} HITS!", (255, 150, 60), WHITE, 22, 0.7)
            pop.combo = True
            world["popups"].append(pop)
        st["maxcombo"] = max(st["maxcombo"], st["combo"])
    if vt is not None:
        charge(vt, dmg * 0.40 * world.get("charge", 1.0))
    victim.last_hit_by = attacker


def on_ko(f, world):
    from .audio import SFX_KO
    a = getattr(f, "last_hit_by", None)
    if f.core and getattr(a, "team_ref", None) is not None and a.team_ref is not f.team_ref:
        a.team_ref.stats["kos"] += 1
    ax, ay = (a.x, a.y) if a is not None else (f.x, f.y + 10)
    world["effects_top"].append(KOFly(f, ax, ay))
    world["effects_top"].append(HitSpark(f.x, f.y, 330, "yellow", 0.5))
    world["effects_top"].append(Shock(f.x, f.y, 150, f.color, 0.5))
    SFX_KO.play()
    cam = world.get("cam")
    if cam and f.core:
        cam.hitstop(0.12)
        cam.slowmo(0.5, 0.35)
        cam.focus(f.x, f.y, 1.3, 0.55)
        cam.flash = 0.2
    world["shake"] = max(world["shake"], 14)
