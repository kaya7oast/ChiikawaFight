"""Shared base for four-ball squads: one attack bar, one routine at a time, everybody counts (core)."""
import math
import random

import pygame

from ..config import *
from ..drawing import *
from .base import BaseFighter


class SquadMember(BaseFighter):
    def __init__(self, char_type, x, y, hp, color, radius, speed):
        super().__init__(char_type, x, y, hp=hp, color=color, radius=radius, speed=speed)

    def free(self):
        """Can the team boss this ball around right now?"""
        return self.alive and not self.in_air and not self.grabbed_by and self.stun_timer <= 0 and "update" not in self.__dict__

    def update(self, dt, enemies, world):
        if not self.alive or self.grabbed_by:
            return
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return
        self.check_enemy_food_pickup(world)
        if self.state == "ROAM":
            self.move_and_bounce(dt)

    def go(self, x, y, speed, dt):
        """Walk towards a point; returns the distance left."""
        d = math.hypot(x - self.x, y - self.y)
        if d > 1:
            s = min(d, speed * dt)
            self.x += (x - self.x) / d * s
            self.y += (y - self.y) / d * s
            self.vx, self.vy = (x - self.x) / d * self.base_speed or 1.0, (y - self.y) / d * self.base_speed or 1.0
        self.clamp_to_walls()
        return max(0.0, d - speed * dt)

    def draw(self, surf, enemies):
        if not self.alive:
            return
        cx, cy = int(self.x), int(self.y)
        hop = int(getattr(self, "hop", 0))
        draw_ball_avatar(surf, self.type, cx, cy - hop, self.radius)
        if self.stun_timer > 0:
            draw_dashed_circle(surf, MEDUSA_PURPLE, (cx, cy), self.radius + 5, 2, 12)


class SquadTeam:
    """Subclass: set MOVES (method names), CD, and implement each move as step_<name>(dt, crew, target, living, world)
    returning True when it is finished. self.t is the time since the move began."""
    MOVES, CD = (), 3.0

    def __init__(self, side):
        self.side = side
        x = ARENA_RECT.left + 95 if side == "LEFT" else ARENA_RECT.right - 95
        cy = ARENA_RECT.centery
        self.fighters = [self.make(i, x + (32 if i % 2 else -32), cy + (i - 1.5) * 62) for i in range(4)]
        self.cd_max, self.cd_timer = self.CD, 0.0
        self.move, self.t, self.idx, self.target = None, 0.0, 0, None
        self.m = {}

    @property
    def cooldown_ratio(self):
        return min(1.0, self.cd_timer / self.cd_max)

    def stop(self):
        for f in self.fighters:
            if f.state == "DANCE":
                f.state = "ROAM"
            f.hop = 0
        self.move = None

    def update(self, dt, enemies, world):
        for f in self.fighters:
            f.update(dt, enemies, world)
        living = [e for e in enemies if e.alive]
        mates = [f for f in self.fighters if f.alive]
        if any("update" in f.__dict__ for f in mates):      # a super (ours or theirs) has hold of someone
            self.stop()
            return
        crew = [f for f in mates if f.free()]
        if not living or not crew:
            self.stop()
            return
        if self.move is None:
            self.cd_timer += dt * sum(f.cd_rate() for f in mates) / len(mates)
            if self.cd_timer >= self.cd_max:
                self.cd_timer = 0.0
                self.move = self.MOVES[self.idx % len(self.MOVES)]
                self.idx += 1
                self.t, self.m = 0.0, {}
                lead = crew[0]
                self.target = min(living, key=lambda e: math.hypot(e.x - lead.x, e.y - lead.y))
                self.begin(world)
            return
        if not self.target.alive:
            self.target = random.choice(living)
        self.t += dt
        for f in crew:
            if f.state in ("ROAM", "DANCE"):
                f.state = "DANCE"
        if getattr(self, "step_" + self.move)(dt, crew, self.target, living, world):
            self.stop()

    def begin(self, world):
        pass
