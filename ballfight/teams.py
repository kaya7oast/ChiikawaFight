"""Team wrappers + the build_team() factory used by the game loop."""
from .config import ARENA_RECT
from . import registry


class SingleBossTeam:
    """A team made of one fighter. Fighter class must expose cd_timer / cd_max."""

    def __init__(self, fighter_cls, side):
        self.side = side
        x_pos = ARENA_RECT.left + 115 if side == "LEFT" else ARENA_RECT.right - 115
        self.boss = fighter_cls(x_pos, ARENA_RECT.centery)
        self.fighters = [self.boss]

    @property
    def cooldown_ratio(self):
        return min(1.0, self.boss.cd_timer / self.boss.cd_max)

    def update(self, dt, enemies, world):
        self.boss.update(dt, enemies, world)


def register_solo(key, name, color, fighter_cls, image=None, token=None):
    """One-liner to register a single-ball character (sprite + roster entry)."""
    registry.register_sprite(key, color, image=image, name=name, token=token)
    registry.register_roster(key, [(name, color)], lambda side: SingleBossTeam(fighter_cls, side))


def build_team(key, side):
    info = registry.ROSTER[key]
    team = info["build"](side)
    team.info = info
    team.meter = 0.0           # SUPER meter, 0-100
    team.stats = {"dealt": 0.0, "best": 0.0, "combo": 0, "combo_t": -9.0, "maxcombo": 0, "supers": 0, "combos": 0, "kos": 0}
    for f in team.fighters:
        f.team_ref = team
    return team


class CompositeTeam:
    """Two (or more) roster teams fighting on the same side, for 2v2."""

    def __init__(self, subs):
        self.subs = subs
        parts = []
        for i, t in enumerate(subs):
            if i:
                parts.append((" + ", (150, 155, 165)))
            parts.extend(t.info["title_parts"])
        self.info = {
            "key": "+".join(t.info["key"] for t in subs),
            "title_parts": parts,
            "name": "".join(p for p, _ in parts),
            "bar_colors": (subs[0].info["bar_colors"][0], subs[-1].info["bar_colors"][0]),
            "portraits": [p for t in subs for p in t.info["portraits"]],
        }

    @property
    def fighters(self):
        return [f for t in self.subs for f in t.fighters]

    @property
    def cooldown_ratio(self):
        return sum(t.cooldown_ratio for t in self.subs) / len(self.subs)

    def update(self, dt, enemies, world):
        for t in self.subs:
            t.update(dt, enemies, world)


def make_boss(team):
    """Boss Raid: a giant, very tanky version of a normal team."""
    solo = sum(1 for f in team.fighters if f.core) == 1
    for f in team.fighters:
        k = 1.85 if solo and f.core else 1.4
        f.boss_scale = k
        f.radius = int(f.radius * k)
        f.hp_scale = 2.5
        f.hp = f.max_hp = f.max_hp * f.hp_scale
        f.boost = 1.1
        f.base_speed *= 0.85
        f.clamp_to_walls()
    team.boss_team = True
    team.meter = 40.0


def build_side(keys, side, boss=False):
    """keys = list of roster keys for one side (1 for 1v1, 2 for 2v2)."""
    teams = [build_team(k, side) for k in keys]
    if boss:
        make_boss(teams[0])
    if len(teams) == 1:
        return teams[0]
    # spread the teams out vertically so they don't spawn on top of each other
    n = len(teams)
    for i, t in enumerate(teams):
        off = (i - (n - 1) / 2) * ARENA_RECT.height / n
        for f in t.fighters:
            f.y += off
            f.clamp_to_walls()
    return CompositeTeam(teams)


def sub_teams(team):
    return team.subs if isinstance(team, CompositeTeam) else [team]


def build_ffa(keys):
    """Free-for-all: one side per fighter, spread around a ring."""
    import math
    sides = []
    n = len(keys)
    for i, k in enumerate(keys):
        t = build_team(k, "LEFT")
        a = -math.pi / 2 + i * math.tau / n
        cx = ARENA_RECT.centerx + math.cos(a) * ARENA_RECT.width * 0.34
        cy = ARENA_RECT.centery + math.sin(a) * ARENA_RECT.height * 0.36
        mx = sum(f.x for f in t.fighters) / len(t.fighters)
        my = sum(f.y for f in t.fighters) / len(t.fighters)
        for f in t.fighters:
            f.x, f.y = cx + (f.x - mx) * 0.7, cy + (f.y - my) * 0.5
            f.clamp_to_walls()
        sides.append(t)
    return sides
