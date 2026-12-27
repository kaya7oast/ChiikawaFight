"""Shared battle simulation + drawing, used by the real match (game.py) and the intro demo (demo.py)."""
import math

import pygame

from . import drawing
from .audio import SFX_BOUNCE
from .config import ARENA_RECT
from .events import step_events, draw_walls, shrunk_rect, FIRST_EVENT
from .juice import Camera, Trail, on_ko, glow
from .scene import draw_shadow, draw_hit_flash, draw_daze_stars
from .stages import FULL
from .supers import step_supers
from .teams import sub_teams


def new_world(demo=False, stage=None):
    return {
        "weeds": [], "foods": [], "floor": [], "projectiles": [], "hazards": [],
        "effects": [], "particles": [], "popups": [], "shake": 0.0,
        "effects_top": [], "pickups": [], "stage": stage or [], "cam": Camera(), "time": 0.0, "demo": demo,
        "event": None, "next_event": FIRST_EVENT, "rage": 1.0, "shrink": 0.0, "super": None, "cutin": None,
        "wind": 0.0, "dim": 0.0, "log": [],
    }


def resolve_ball_collisions(fighters_list):
    roaming = [
        f for f in fighters_list
        if f.alive and not f.in_air and not f.grabbed_by and not f.hidden and "update" not in f.__dict__ and f.state in f.COLLIDE_STATES
    ]
    for i in range(len(roaming)):
        for j in range(i + 1, len(roaming)):
            b1, b2 = roaming[i], roaming[j]
            dx, dy = b2.x - b1.x, b2.y - b1.y
            dist = math.hypot(dx, dy)
            min_d = b1.radius + b2.radius
            if 0 < dist < min_d:
                nx, ny = dx / dist, dy / dist
                overlap = (min_d - dist) * 0.5
                b1.x -= nx * overlap
                b1.y -= ny * overlap
                b2.x += nx * overlap
                b2.y += ny * overlap
                s1, s2 = b1.bounce_speed(), b2.bounce_speed()
                b1.vx, b2.vx = -nx * s1, nx * s2
                b1.vy, b2.vy = -ny * s1, ny * s2
                SFX_BOUNCE.play()


def step_battle(team_left, team_right, world, dt):
    """One simulation tick (fighters, projectiles, hazards, collisions)."""
    ARENA_RECT.update(shrunk_rect(world))
    try:
        _step(team_left, team_right, world, dt)
    finally:
        ARENA_RECT.update(FULL)


def _step(team_left, team_right, world, dt):
    all_fighters = team_left.fighters + team_right.fighters
    world["time"] += dt
    was_alive = [f for f in all_fighters if f.alive]
    for f in all_fighters:
        f.update_status(dt, world)
        if world["shrink"] > 0 and f.alive and not f.grabbed_by:
            f.clamp_to_walls()
    team_left.update(dt, team_right.fighters, world)
    team_right.update(dt, team_left.fighters, world)

    world["weeds"] = [w for w in world["weeds"] if w.alive]
    world["foods"] = [f for f in world["foods"] if f.alive]

    for key in ("floor", "projectiles", "hazards"):
        for obj in world[key]:
            targets = team_left.fighters if obj.owner in team_right.fighters else team_right.fighters
            obj.update(dt, targets, world)
        world[key] = [o for o in world[key] if o.alive]

    for o in world["stage"]:
        o.update(dt, all_fighters, world)
    teams = sub_teams(team_left) + sub_teams(team_right)
    step_events(world, teams, all_fighters, dt)
    resolve_ball_collisions(all_fighters)
    for f in was_alive:
        if not f.alive:
            on_ko(f, world)
    step_supers(world, teams, dt)


def step_fx(all_fighters, world, dt):
    """Effects / particles / popups / hit flash / screen shake (runs even after the match ends)."""
    for key in ("effects", "effects_top", "particles", "popups"):
        for obj in world[key]:
            obj.update(dt)
        world[key] = [o for o in world[key] if o.life > 0]
    for f in all_fighters:
        if f.hit_flash > 0:
            f.hit_flash -= dt
        if f.squash > 0:
            f.squash -= dt
    world["shake"] = max(0.0, world["shake"] - 40.0 * dt)


def _pose(f, t):
    """Squash & stretch + lean, applied to whatever picture the fighter draws."""
    q = max(0.0, f.squash)
    w = math.sin(q * 34) * q * 1.5
    breathe = math.sin(t * 5 + f.radius) * 0.022
    lean = max(-13.0, min(13.0, -(f.vx + f.kb_vx) * 0.034)) if f.state == "ROAM" else 0.0
    drawing.POSE[:] = [1 + w - breathe, 1 - w + breathe, lean]


def draw_battle(frame, team_left, team_right, world, t, arena_surf, arena_pos):
    ARENA_RECT.update(shrunk_rect(world))
    try:
        _draw(frame, team_left, team_right, world, t, arena_surf, arena_pos)
    finally:
        ARENA_RECT.update(FULL)
        drawing.POSE[:] = [1.0, 1.0, 0.0]


_DIM = {}


def _draw(frame, team_left, team_right, world, t, arena_surf, arena_pos):
    """Arena + everything inside it."""
    frame.blit(arena_surf, arena_pos)
    draw_walls(frame, world, t)
    for o in world["stage"]:
        o.draw(frame)
    clip = frame.get_clip()
    frame.set_clip(FULL)
    for key in ("floor", "weeds", "foods", "pickups"):
        for obj in world[key]:
            obj.draw(frame)

    # supers turn the lights down so their glow pops
    sup = world["super"]
    want = sup.dim if sup and not world["cutin"] else 0.0
    world["dim"] += (want - world["dim"]) * 0.14
    if world["dim"] > 0.03:
        d = _DIM.get("s")
        if d is None:
            d = _DIM["s"] = pygame.Surface(FULL.size)
            d.fill((255, 0, 255))
            d.set_colorkey((255, 0, 255))
            pygame.draw.rect(d, (22, 14, 48), d.get_rect(), border_radius=16)
        d.set_alpha(int(255 * world["dim"]))
        frame.blit(d, FULL)

    for key in ("effects", "projectiles"):
        for obj in world[key]:
            obj.draw(frame)
    frame.set_clip(clip)
    held = sup.held if sup else ()
    if sup and not held and world["hazards"] and world["hazards"][0] is sup and getattr(sup, "under", False):
        sup.draw(frame)

    all_fighters = team_left.fighters + team_right.fighters
    for f in all_fighters:
        if f.alive and not f.in_air and f not in held:
            draw_shadow(frame, f.x, f.y, f.radius)
            if f.team_ref is not None and f.core and f.team_ref.meter >= 85 and not world["demo"]:
                p = 0.5 + 0.5 * math.sin(t * 9)
                pygame.draw.circle(frame, (255, 206, 90), (int(f.x), int(f.y)), int(f.radius + 9 + p * 5), 3)

    pairs = [(f, team_right.fighters if f in team_left.fighters else team_left.fighters) for f in all_fighters]
    for f, enemies in sorted(pairs, key=lambda item: item[0].draw_layer):
        if f.hidden or f in held:
            continue
        _pose(f, t)
        f.draw(frame, enemies)
        drawing.POSE[:] = [1.0, 1.0, 0.0]
        if f.alive and f.hit_flash > 0 and not f.in_air:
            draw_hit_flash(frame, f.x, f.y, f.radius, f.hit_flash)
        if f.alive and f.daze_timer > 0:
            draw_daze_stars(frame, f.x, f.y - f.radius - 10, t)

    for obj in world["hazards"]:
        if not getattr(obj, "under", False):
            obj.draw(frame)
    for o in world["stage"]:
        if hasattr(o, "draw_top"):
            o.draw_top(frame)
    for key in ("particles", "effects_top", "popups"):
        for obj in world[key]:
            obj.draw(frame)
