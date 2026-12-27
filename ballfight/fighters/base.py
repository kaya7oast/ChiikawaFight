import math
import random

import pygame

from ..config import *
from ..audio import *
from ..effects import *
from .. import juice


# ==========================================
# MODULAR BASE FIGHTER
# ==========================================
class BaseFighter:
    hud = True    # show an HP bar on the team card
    core = True   # team loses when all *core* fighters are dead (minions like vines/mermaids aren't core)
    # States in which this ball physically bounces off other balls (override per character if needed)
    COLLIDE_STATES = {"ROAM", "COUNTER", "SPIN", "CRAZY_BOUNCE", "TAIL_STARTUP", "TAIL_SPIN", "TAIL_PAUSE", "MEDUSA_STARTUP"}

    def __init__(self, char_type, x, y, hp, color, radius=29, speed=225.0):
        self.type = char_type
        self.x = float(x)
        self.y = float(y)
        self.hp = self.max_hp = float(round(hp * HP_MULT))
        self.color = color
        self.radius = radius
        self.base_speed = speed

        ang = random.uniform(0, math.tau)
        self.vx = math.cos(ang) * self.base_speed
        self.vy = math.sin(ang) * self.base_speed
        self.weapon_angle = random.uniform(0, math.tau)

        self.state = "ROAM"
        self.state_timer = 0.0
        self.stun_timer = 0.0
        self.grabbed_by = None
        self.in_air = False
        self.dmg_taken_mult = 1.0
        self.hit_flash = 0.0  # white flash timer when damaged

        # Shared status effects (used by any character)
        self.dmg_mult = 1.0        # outgoing damage multiplier (buffs)
        self.cd_rate_mult = 1.0    # attack-bar fill speed multiplier (buffs/debuffs)
        self.daze_timer = 0.0      # dazed = attack bar fills 50% slower
        self.kb_vx = 0.0           # knockback velocity (applied on top of normal movement)
        self.kb_vy = 0.0
        self.kb_wall_damage = False
        self.kb_attacker = None
        self.kb_wall_cd = 0.0
        self.kb_wall_daze = 0.0    # daze applied when a knockback slams them into a wall
        self.attached_by = None    # something latched on (e.g. Chiikabu) -> attack bar 30% slower
        self.sealed = 0.0          # stuck in the Witch's toy box: attack + SUPER bars stand still
        self.hexed = 0.0           # hit by a hex orb: attack bar 40% slower
        self.cd_slow_timer = 0.0   # e.g. Siren's flood: attack bar 10% slower while > 0

        # Supers / events / game feel
        self.team_ref = None       # the roster team this ball belongs to (holds the SUPER meter + stats)
        self.armor = 1.0           # extra damage-taken multiplier (0 = untouchable, used during supers)
        self.fever = 1.0           # attack-bar multiplier from the FEVER event
        self.boost = 1.0           # outgoing damage multiplier from events / boss mode
        self.hp_scale = 1.0
        self.boss_scale = 1.0      # > 1 in Boss Raid
        self.squash = 0.0          # squash & stretch timer
        self.hidden = False
        self.look = None           # sprite key to be drawn as instead (the Witch's body swap)

    # ---------- shared status helpers ----------
    def cd_rate(self):
        """Multiply dt by this when filling the attack bar."""
        rate = self.fever * self.cd_rate_mult * (0.5 if self.daze_timer > 0 else 1.0)
        if self.attached_by is not None and self.attached_by.alive:
            rate *= 0.7  # latched on (Chiikabu): attack bar 30% slower
        if self.cd_slow_timer > 0:
            rate *= 0.9
        if self.hexed > 0:
            rate *= 0.6
        if juice.bars_frozen(self.team_ref) or (self.sealed > 0 and self.stun_timer > 0):
            return 0.0
        return rate

    def apply_daze(self, duration):
        if self.alive:
            self.daze_timer = max(self.daze_timer, duration)

    def apply_knockback(self, vx, vy, attacker=None, wall_damage=False, wall_daze=0.0):
        if not self.alive or self.in_air or self.grabbed_by:
            return
        self.kb_vx += vx
        self.kb_vy += vy
        self.kb_attacker = attacker
        self.kb_wall_damage = self.kb_wall_damage or wall_damage
        self.kb_wall_daze = max(self.kb_wall_daze, wall_daze)

    def update_status(self, dt, world):
        """Called once per frame by the game loop for every fighter."""
        if self.daze_timer > 0:
            self.daze_timer -= dt
        if self.kb_wall_cd > 0:
            self.kb_wall_cd -= dt
        self.sealed = max(0.0, self.sealed - dt)
        self.hexed = max(0.0, self.hexed - dt)
        if self.cd_slow_timer > 0:
            self.cd_slow_timer -= dt
        if self.attached_by is not None and not self.attached_by.alive:
            self.attached_by = None
        spd = math.hypot(self.kb_vx, self.kb_vy)
        if spd < 25 or not self.alive or self.in_air or self.grabbed_by:
            self.kb_vx = self.kb_vy = 0.0
            self.kb_wall_damage = False
            self.kb_wall_daze = 0.0
            return
        self.x += self.kb_vx * dt
        self.y += self.kb_vy * dt
        decay = math.exp(-3.0 * dt)
        self.kb_vx *= decay
        self.kb_vy *= decay
        hit = False
        if self.x - self.radius < ARENA_RECT.left:
            self.x, self.kb_vx, hit = ARENA_RECT.left + self.radius, abs(self.kb_vx) * 0.6, True
        elif self.x + self.radius > ARENA_RECT.right:
            self.x, self.kb_vx, hit = ARENA_RECT.right - self.radius, -abs(self.kb_vx) * 0.6, True
        if self.y - self.radius < ARENA_RECT.top:
            self.y, self.kb_vy, hit = ARENA_RECT.top + self.radius, abs(self.kb_vy) * 0.6, True
        elif self.y + self.radius > ARENA_RECT.bottom:
            self.y, self.kb_vy, hit = ARENA_RECT.bottom - self.radius, -abs(self.kb_vy) * 0.6, True
        if hit and self.kb_wall_damage and self.kb_wall_cd <= 0 and spd > 160:
            self.kb_wall_cd = 0.18
            dmg = max(3, min(9, int(round(spd / 110))))  # faster slam = more damage
            self.receive_damage(dmg, self.kb_attacker, world)
            world["effects"].append(RingEffect(self.x, self.y, self.radius + 14, (255, 255, 255)))
            if self.kb_wall_daze > 0:
                self.apply_daze(self.kb_wall_daze)
                world["popups"].append(FloatingPopup(self.x, self.y - 50, "DAZED", (245, 190, 60), WHITE, 16, 0.9))
                self.kb_wall_daze = 0.0

    def bounce_speed(self):
        """Speed this ball leaves a ball-to-ball collision with."""
        return self.base_speed

    @property
    def draw_layer(self):
        """Higher = drawn later (on top). In-air fighters go on top."""
        return 1 if self.in_air else 0

    @property
    def alive(self):
        return self.hp > 0

    def apply_stun(self, duration, world):
        if not self.alive or self.in_air:
            return
        self.stun_timer = max(self.stun_timer, duration)

    def receive_damage(self, amount, attacker, world):
        """Clean damage pipeline: shows only numeric damage popups (-15, -20, etc.)."""
        if not self.alive or self.in_air:
            return False

        if self.armor <= 0:
            return False
        actual = amount * self.dmg_taken_mult * self.armor * getattr(attacker, "boost", 1.0)
        self.hp = max(0.0, self.hp - actual)
        (SFX_HEAVY if actual >= 14 else SFX_HIT).play()
        juice.on_damage(self, attacker, actual, world)
        self.hit_flash = 0.14
        world["shake"] = max(world.get("shake", 0.0), min(9.0, actual * 0.22))
        num_val = max(1, int(round(actual)))
        col = attacker.color if attacker else HP_GREEN
        pop = getattr(self, "_dmg_pop", None)
        if pop is not None and pop.life > 0.32 and pop in world["popups"]:
            pop.add(num_val, self.x, self.y - 28)          # quick hits add up in one number
        elif juice.SET["numbers"]:
            pop = self._dmg_pop = FloatingPopup(self.x, self.y - 28, f"-{num_val}", col, WHITE, min(40, 20 + num_val // 2))
            pop.total = num_val
            world["popups"].append(pop)
        for _ in range(0 if juice.SET["calm"] else min(8, 2 + num_val // 4)):
            world["particles"].append(Particle(self.x, self.y, col, 180))
        return True

    def check_enemy_food_pickup(self, world):
        """If a non-Usagi fighter touches Usagi's spawned food first, they heal +1 HP."""
        for f_item in world["foods"]:
            if f_item.alive and f_item.claimed_by is None and f_item.owner is not self:
                if math.hypot(self.x - f_item.x, self.y - f_item.y) <= self.radius + f_item.radius:
                    f_item.alive = False
                    self.hp = min(self.max_hp, self.hp + 1.0)
                    SFX_WEED.play()
                    world["popups"].append(
                        FloatingPopup(self.x, self.y - 28, "+1", HP_GREEN, WHITE, 20)
                    )

    def move_and_bounce(self, dt, speed_override=None):
        spd = speed_override if speed_override is not None else self.base_speed
        cur = math.hypot(self.vx, self.vy)
        if cur > 0:
            self.vx = (self.vx / cur) * spd
            self.vy = (self.vy / cur) * spd
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.weapon_angle += 3.0 * dt
        return self.bounce_walls()

    def clamp_to_walls(self):
        hit_wall = False
        if self.x - self.radius <= ARENA_RECT.left:
            self.x = ARENA_RECT.left + self.radius
            hit_wall = True
        elif self.x + self.radius >= ARENA_RECT.right:
            self.x = ARENA_RECT.right - self.radius
            hit_wall = True
        if self.y - self.radius <= ARENA_RECT.top:
            self.y = ARENA_RECT.top + self.radius
            hit_wall = True
        elif self.y + self.radius >= ARENA_RECT.bottom:
            self.y = ARENA_RECT.bottom - self.radius
            hit_wall = True
        return hit_wall

    def bounce_walls(self):
        bounced = False
        if self.x - self.radius < ARENA_RECT.left:
            self.x = ARENA_RECT.left + self.radius
            self.vx = abs(self.vx)
            bounced = True
        elif self.x + self.radius > ARENA_RECT.right:
            self.x = ARENA_RECT.right - self.radius
            self.vx = -abs(self.vx)
            bounced = True

        if self.y - self.radius < ARENA_RECT.top:
            self.y = ARENA_RECT.top + self.radius
            self.vy = abs(self.vy)
            bounced = True
        elif self.y + self.radius > ARENA_RECT.bottom:
            self.y = ARENA_RECT.bottom - self.radius
            self.vy = -abs(self.vy)
            bounced = True

        if bounced and not self.in_air:
            self.squash = max(self.squash, 0.14)
            SFX_BOUNCE.play()
        return bounced


# ==========================================
