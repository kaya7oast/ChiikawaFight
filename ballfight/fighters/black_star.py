"""
Black Star (280 HP, 1.4s attack bar) - every attack is a random wish, and every wish has a price ~2.4s later
- WISH FOR POWER: three comets drop on the foe (17 each).      PRICE: one drops on him (6).
- WISH FOR SPEED: three lightning dashes through the foe (15).  PRICE: he sits dizzy for 0.5s.
- WISH FOR LOVE:  gravity drags foes in, four pulses (10).      PRICE: he gets flung into a wall.
- WISH FOR LIFE:  heals 26.                                    PRICE: the foe heals 8.
Pictures: black_star.png, black_star_fly.png (dashing), star.png (granting a wish), star_mini_1..3.png (comets),
star_angry.png (his super)
"""
import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from ..drawing import *
from ..juice import Shock, HitSpark
from ..assets import get_avatar
from ..registry import register_sprite
from ..teams import register_solo
from .base import BaseFighter

NIGHT = (104, 84, 160)
GLOW = (190, 150, 255)
LOVE_R = 150      # reach of the LOVE pulses
STARS = ["STAR_MINI_1", "STAR_MINI_2", "STAR_MINI_3"]
WISHES = {"POWER": (255, 150, 110), "SPEED": (255, 224, 110), "LOVE": (255, 140, 190), "LIFE": (130, 220, 140)}


class Comet:
    """Falls on a marked spot. foes=False means it is the price: it lands on its own summoner."""
    def __init__(self, owner, x, y, delay=0.0, dmg=17.0, me=False, R=60):
        self.owner, self.x, self.y, self.me, self.dmg, self.R = owner, x, y, me, dmg, R
        self.x = max(ARENA_RECT.left + 25, min(ARENA_RECT.right - 25, x))
        self.y = max(ARENA_RECT.top + 25, min(ARENA_RECT.bottom - 25, y))
        self.t, self.fall, self.alive = -delay, 0.62, True
        self.pic = "BLACK_STAR" if me else random.choice(STARS)

    def update(self, dt, enemies, world):
        self.t += dt
        if self.t < self.fall:
            return
        self.alive = False
        SFX_BOOM.play()
        world["shake"] = max(world["shake"], 6)
        world["effects"].append(Shock(self.x, self.y, self.R + 24, GLOW))
        world["effects_top"].append(HitSpark(self.x, self.y, self.R * 3.6, "white", 0.35))
        for e in ([self.owner] if self.me else enemies):
            if e.alive and not e.in_air and math.hypot(e.x - self.x, e.y - self.y) < self.R + e.radius * 0.7:
                e.receive_damage(self.dmg if self.me else self.dmg * self.owner.dmg_mult, None if self.me else self.owner, world)

    def draw(self, surf):
        if self.t < 0:
            return
        u = self.t / self.fall
        col = (255, 120, 120) if self.me else GLOW
        pygame.draw.circle(surf, col, (int(self.x), int(self.y)), self.R, 3)
        pygame.draw.circle(surf, col, (int(self.x), int(self.y)), max(2, int(self.R * u)), 1)
        k = (1 - u) * 360
        x, y = self.x + k * 0.45, self.y - k
        clip = surf.get_clip()
        surf.set_clip(ARENA_RECT)
        for i in range(7, 0, -1):
            pygame.draw.circle(surf, tuple(int(c * (0.35 + 0.65 * (1 - i / 8))) for c in col), (int(x + i * 8), int(y - i * 17)), max(2, 13 - i))
        img = get_avatar(self.pic, 44 if self.R > 40 else 34)
        if img:
            img = pygame.transform.rotate(img, int(self.t * 700) // 15 * 15)
            surf.blit(img, img.get_rect(center=(int(x), int(y))))
        else:
            pygame.draw.circle(surf, WHITE, (int(x), int(y)), 11)
        surf.set_clip(clip)


class BlackStarFighter(BaseFighter):
    def __init__(self, x, y):
        super().__init__("BLACK_STAR", x, y, hp=280, color=NIGHT, radius=29, speed=215.0)
        self.cd_max, self.cd_timer = 1.4, 0.0
        self.bag, self.wish, self.price = [], None, []
        self.n, self.dir, self.hit, self.t = 0, (1.0, 0.0), set(), 0.0

    def pay(self, wish, living, world):
        world["popups"].append(FloatingPopup(self.x, self.y - 56, "THE PRICE...", (170, 90, 130), WHITE, 17, 1.0))
        if wish == "POWER":
            world["projectiles"].append(Comet(self, self.x, self.y, 0, 6.0, True))
        elif wish == "SPEED":
            self.apply_stun(0.5, world)
        elif wish == "LOVE":
            a = random.uniform(0, math.tau)
            self.apply_knockback(math.cos(a) * 900, math.sin(a) * 900, None, wall_damage=True)
        elif living:
            e = min(living, key=lambda e: e.hp / e.max_hp)
            e.hp = min(e.max_hp, e.hp + 8)
            world["popups"].append(FloatingPopup(e.x, e.y - 40, "+8", HP_GREEN, WHITE, 18))

    def update(self, dt, enemies, world):
        if not self.alive or self.grabbed_by:
            return
        self.t += dt
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return
        self.check_enemy_food_pickup(world)
        living = [e for e in enemies if e.alive]
        due = [p for p in self.price if p[0] <= self.t] if self.state == "ROAM" else []
        for p in due:
            self.price.remove(p)
            self.pay(p[1], living, world)
        near = min(living, key=lambda e: math.hypot(e.x - self.x, e.y - self.y)) if living else None
        if near is None:
            self.state = "ROAM"

        if self.state == "WISH":
            self.state_timer -= dt
            if self.state_timer <= 0:
                w = self.wish
                self.price.append((self.t + 2.4, w))
                self.state = "ROAM"
                if w == "POWER":
                    for i in range(3):
                        e = random.choice(living)
                        world["projectiles"].append(Comet(self, e.x + e.vx * 0.4 * (i > 0) + random.uniform(-30, 30), e.y + e.vy * 0.4 * (i > 0) + random.uniform(-30, 30), i * 0.2, R=70))
                elif w == "LIFE":
                    self.hp = min(self.max_hp, self.hp + 26)
                    SFX_HEAL.play()
                    world["popups"].append(FloatingPopup(self.x, self.y - 40, "+26", HP_GREEN, WHITE, 24))
                elif w == "SPEED":
                    self.state, self.state_timer, self.n = "DASH", 0.0, 3
                else:
                    self.state, self.state_timer, self.n = "PULL", 1.5, 0
            return
        if self.state == "DASH":
            self.state_timer -= dt
            if self.state_timer <= 0:
                if self.n <= 0:
                    self.state = "ROAM"
                    return
                self.n -= 1
                a = math.atan2(near.y - self.y, near.x - self.x)
                self.dir, self.hit, self.state_timer = (math.cos(a), math.sin(a)), set(), 0.3
                SFX_SLASH.play()
            self.x += self.dir[0] * 960 * dt
            self.y += self.dir[1] * 960 * dt
            self.clamp_to_walls()
            for e in living:
                if e not in self.hit and math.hypot(e.x - self.x, e.y - self.y) < self.radius + e.radius:
                    self.hit.add(e)
                    e.receive_damage(15.0 * self.dmg_mult, self, world)
            return
        if self.state == "PULL":
            self.state_timer -= dt
            for e in living:
                if e.in_air or e.grabbed_by:
                    continue
                d = math.hypot(self.x - e.x, self.y - e.y) or 1
                if d > self.radius + e.radius + 8:
                    e.x += (self.x - e.x) / d * 250 * dt
                    e.y += (self.y - e.y) / d * 250 * dt
                    e.clamp_to_walls()
            if int((1.5 - self.state_timer) / 0.36) > self.n:
                self.n += 1
                SFX_BOUNCE.play()
                world["effects"].append(Shock(self.x, self.y, LOVE_R, WISHES["LOVE"], 0.3))
                for e in living:
                    if math.hypot(self.x - e.x, self.y - e.y) < LOVE_R + e.radius:
                        e.receive_damage(10.0 * self.dmg_mult, self, world)
            if self.state_timer <= 0:
                self.state = "ROAM"
            return

        self.move_and_bounce(dt)
        if living:
            self.cd_timer += dt * self.cd_rate()
            if self.cd_timer >= self.cd_max:
                self.cd_timer = 0.0
                if not self.bag:                     # shuffled bag: random, but no streaks
                    self.bag = random.sample(list(WISHES), 4)
                self.wish = self.bag.pop()
                self.state, self.state_timer = "WISH", 0.55
                SFX_CHARGE.play()
                world["popups"].append(FloatingPopup(self.x, self.y - 56, f"WISH: {self.wish}", WISHES[self.wish], WHITE, 18, 1.1))

    def draw(self, surf, enemies):
        if not self.alive:
            return
        cx, cy = int(self.x), int(self.y)
        col = WISHES.get(self.wish, GLOW) if self.state != "ROAM" else GLOW
        if self.state == "DASH":
            for k in range(5, 0, -1):
                pygame.draw.circle(surf, col, (int(cx - self.dir[0] * k * 20), int(cy - self.dir[1] * k * 20)), max(3, self.radius - k * 5))
        for i in range(5):                           # orbiting sparkles, faster while wishing
            a = self.t * (6 if self.state == "WISH" else 2) + i * math.tau / 5
            r = self.radius + 11 + math.sin(self.t * 4 + i) * 3
            pygame.draw.circle(surf, col, (int(cx + math.cos(a) * r), int(cy + math.sin(a) * r)), 4)
        # he poses as a sweet yellow star while granting a wish, and streaks along in his flying picture
        pic = {"WISH": "WISH_STAR", "DASH": "BLACK_STAR_FLY"}.get(self.state, self.type)
        if self.look:
            pic = self.type
        draw_ball_avatar(surf, pic if get_avatar(pic, 58) else self.type, cx, int(cy + math.sin(self.t * 4) * 3), self.radius)
        for i, (due, w) in enumerate(self.price):    # unpaid wishes hang over his head
            pygame.draw.circle(surf, (60, 44, 76), (cx - 8 + i * 16, cy - self.radius - 14), 6)
            pygame.draw.circle(surf, WISHES[w], (cx - 8 + i * 16, cy - self.radius - 14), 4)
        if self.stun_timer > 0:
            draw_dashed_circle(surf, MEDUSA_PURPLE, (cx, cy), self.radius + 6, 3, 16)


register_solo("BLACK_STAR", "Black Star", NIGHT, BlackStarFighter, image=["black_star", "blackstar"], token="B")
for _k, _f in [("WISH_STAR", "star"), ("STAR_ANGRY", "star_angry"), ("BLACK_STAR_FLY", "black_star_fly")] + [(k, k.lower()) for k in STARS]:
    register_sprite(_k, (255, 236, 130) if "FLY" not in _k else NIGHT, image=_f, name="Black Star")
