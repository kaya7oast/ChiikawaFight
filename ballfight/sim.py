"""Shared battle simulation + drawing, used by game.py."""
import math

import pygame

from . import drawing
from .audio import SFX_BOUNCE
from .events import step_events, FIRST_EVENT
from .juice import Camera, Trail, on_ko, glow
from .scene import draw_shadow, draw_hit_flash, draw_daze_stars
from .store import SET
from .stages import FULL
from .supers import step_supers
from .teams import sub_teams


def new_world(demo=False, stage=None, events=True):
    return {
        "weeds": [], "foods": [], "floor": [], "projectiles": [], "hazards": [],
        "effects": [], "particles": [], "popups": [], "shake": 0.0,
        "effects_top": [], "pickups": [], "stage": stage or [], "cam": Camera(), "time": 0.0, "demo": demo,
        "event": None, "next_event": FIRST_EVENT, "events_on": events, "super": None, "cutin": None,
        "effigies": [], "wind": 0.0, "dim": 0.0,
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


def side_of(owner):
    """Side index of a fighter (helpers and summons point at their owner)."""
    while not hasattr(owner, "side_key"):
        owner = owner.owner
    return owner.side_key


def step_battle(sides, world, dt):
    """One simulation tick. sides = list of teams; everyone on another side is an enemy (2 sides, or 4-6 in FFA)."""
    all_fighters = []
    for i, team in enumerate(sides):
        for f in team.fighters:
            f.side_key = i
            all_fighters.append(f)
    world["time"] += dt
    was_alive = [f for f in all_fighters if f.alive]
    for f in all_fighters:
        f.update_status(dt, world)
    for d in world["effigies"]:
        d.tick(dt, all_fighters, world)
    world["effigies"] = [d for d in world["effigies"] if d.left > 0]
    # What each side can hit = every other side + any grey copy (the Witch's super). A side can also hit the copy of
    # its own fighter by mistake, except Kani: she fires from the middle.
    foes = []
    for i, team in enumerate(sides):
        foes.append([f for f in all_fighters if f.side_key != i]
                    + [d for d in world["effigies"] if d.foe.side_key != i or d.foe.type != "KANI"])
    for i, team in enumerate(sides):
        team.update(dt, foes[i], world)

    world["weeds"] = [w for w in world["weeds"] if w.alive]
    world["foods"] = [f for f in world["foods"] if f.alive]

    for key in ("floor", "projectiles", "hazards"):
        for obj in world[key]:
            obj.update(dt, foes[side_of(obj.owner)], world)
        world[key] = [o for o in world[key] if o.alive]

    for o in world["stage"]:
        o.update(dt, all_fighters, world)
    teams = [t for side in sides for t in sub_teams(side)]
    step_events(world, teams, all_fighters, dt)
    resolve_ball_collisions(all_fighters)
    for f in was_alive:
        if not f.alive:
            on_ko(f, world)
    step_supers(world, teams, dt, sides)
    seen, keep = {}, []
    for p in reversed(world["popups"]):          # the same word twice in one spot: only the newest stays
        text = getattr(p, "text", "")
        if text[:1] not in "-+" and any(abs(p.x - x) < 90 and abs(p.y - y) < 90 for x, y in seen.get(text, ())):
            continue
        seen.setdefault(text, []).append((p.x, p.y))
        keep.append(p)
    world["popups"] = keep[::-1]
    if len(world["popups"]) > 14:
        del world["popups"][:-14]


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
        if getattr(f, "slip", 0) > 0:     # slipped on a spill: spin on the spot
            f.slip -= dt
            f.spin, f.spin_sink, f.spin_at = f.slip * 1030, 0.0, world["time"]
    world["shake"] = max(0.0, world["shake"] - 40.0 * dt)


def _pose(f, t):
    """Squash & stretch + lean, applied to whatever picture the fighter draws."""
    q = max(0.0, f.squash)
    w = math.sin(q * 34) * q * 1.5
    breathe = math.sin(t * 5 + f.radius) * 0.022
    lean = max(-13.0, min(13.0, -(f.vx + f.kb_vx) * 0.034)) if f.state == "ROAM" else 0.0
    if t - getattr(f, "spin_at", -9) < 0.06:   # being thrown around by a super (Siren's whirlpool)
        lean, w = f.spin % 360, f.spin_sink
        drawing.POSE[:] = [1 - w, 1 - w, lean]
        return
    drawing.POSE[:] = [1 + w - breathe, 1 - w + breathe, lean]


def draw_battle(frame, sides, world, t, arena_surf, arena_pos):
    try:
        _draw(frame, sides, world, t, arena_surf, arena_pos)
    finally:
        drawing.POSE[:] = [1.0, 1.0, 0.0]
        drawing.LOOK[:] = [None, None]


_DIM = {}


def _draw(frame, sides, world, t, arena_surf, arena_pos):
    """Arena + everything inside it."""
    frame.blit(arena_surf, arena_pos)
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
    if sup and world["hazards"] and world["hazards"][0] is sup and getattr(sup, "under", False):
        sup.draw(frame)

    for d in world["effigies"]:
        d.draw(frame)
    all_fighters = [f for side in sides for f in side.fighters]
    for f in all_fighters:
        if f.alive and not f.in_air and f not in held:
            draw_shadow(frame, f.x, f.y, f.radius)
            if f.team_ref is not None and f.core and f.team_ref.meter >= 85 and not world["demo"]:
                p = 0.5 + 0.5 * math.sin(t * 9)
                pygame.draw.circle(frame, (255, 206, 90), (int(f.x), int(f.y)), int(f.radius + 9 + p * 5), 3)

    pairs = [(f, [e for e in all_fighters if getattr(e, "side_key", 0) != getattr(f, "side_key", 1)]) for f in all_fighters]
    for f, enemies in sorted(pairs, key=lambda item: item[0].draw_layer):
        if f.hidden or f in held:
            continue
        _pose(f, t)
        drawing.LOOK[:] = [f.type, f.look]
        f.draw(frame, enemies)
        drawing.LOOK[:] = [None, None]
        drawing.POSE[:] = [1.0, 1.0, 0.0]
        if f.alive and f.hit_flash > 0 and not f.in_air:
            draw_hit_flash(frame, f.x, f.y, f.radius, f.hit_flash)
        if f.alive and f.daze_timer > 0:
            draw_daze_stars(frame, f.x, f.y - f.radius - 10, t)

    if sup and hasattr(sup, "draw_band") and world["hazards"] and world["hazards"][0] is sup:
        sup.draw_band(frame)
    for obj in world["hazards"]:
        if not getattr(obj, "under", False):
            obj.draw(frame)
    for o in world["stage"]:
        if hasattr(o, "draw_top"):
            o.draw_top(frame)
    for key in ("particles", "effects_top", "popups") if SET["numbers"] else ("particles", "effects_top"):
        for obj in world[key]:
            obj.draw(frame)
