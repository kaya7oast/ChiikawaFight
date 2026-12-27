"""SETTINGS, STATS and the CHARACTER JOURNAL: everything that does not need to sit on the main menu."""
import pygame

from . import registry, store
from .audio import duck_music
from .combos import partners
from .config import WIDTH, WHITE, DEKATSUYO_GOLD
from .drawing import draw_outlined_text
from .fonts import get_font, fit_font
from .stages import STAGES
from .store import SET
from .supers import SUPERS

INK = (78, 66, 92)
GREY = (206, 200, 214)

MOVES = {
    "DUO": [("Stick Charge", "one charges in with the sasumata"),
            ("Partner Spin", "the other follows up with a spin"),
            ("Weeding", "pulls weeds for permanent buffs"),
            ("Avenge", "+10 dmg & +15 HP if the partner falls")],
    "MOMONGA": [("Dekatsuyo", "summons Dekatsuyo to crash on the enemy"),
                ("Shout", "a cone shout after a miss: knockback + daze"),
                ("Crybaby", "misses twice -> cries, Kani throws books")],
    "RAKKO": [("Sword Spin", "charges in and spins the sword"),
              ("Pink Car", "rams across the arena in the car"),
              ("Counter", "parries hits and strikes back")],
    "USAGI": [("Spin", "3-hit tracking spin"),
              ("Seeds", "spits 5 watermelon seeds"),
              ("Yahoo!", "5s bounce frenzy, faster + tankier"),
              ("Snacks", "eats food to heal")],
    "ANOKO": [("Triple Claw", "three lunging claw swipes"),
              ("Pounce Throw", "grabs, swings, hurls into a wall"),
              ("Tail Swipe", "double spin, swats projectiles"),
              ("Medusa Stare", "cone stare that petrifies")],
    "KURIMANJU": [("Can Toss", "ricochets, leaves slippery spills"),
                  ("Drunken Stagger", "zigzag bumps into a stick swing"),
                  ("Haaaah", "boozy breath in front, dazes"),
                  ("Tipsy", "3rd drink: ATK or DEF buff, then a nap")],
    "SHISA": [("Ramen Lob", "bowls that leave burning pools"),
              ("Yoroi-san", "her sensei charges across"),
              ("Study", "pauses to study, +7 dmg forever")],
    "KANI": [("Book Toss", "4 bouncing books in a cross"),
             ("Reading", "reads in the middle, letters fly"),
             ("Momonga Assist", "Momonga charges every 15s")],
    "CHIIKABU": [("Horn Charge", "rushes in, wall slams daze"),
                 ("Latch On", "sticks on and nibbles"),
                 ("Big Form", "transforms: dive + punch"),
                 ("Last Stand", "survives one lethal hit")],
    "PAJAMA": [("Conga Line", "single file, straight through you"),
               ("Broom Spin", "all spin on the spot: 20 a broom, +10 per one down"),
               ("Sing-Along", "homing music notes"),
               ("Encore", "when one falls the rest heal 15 and hit harder")],
    "GOBLIN": [("Rob", "steals your SUPER and 2 HP, then runs"),
               ("Gang Up", "piles on, your attack bar crawls"),
               ("Rocks", "everyone lobs a stone"),
               ("Scatter", "fast + tough while carrying loot"),
               ("Grudge", "when one falls, a random survivor heals 25")],
    "BLACK_STAR": [("Power / Speed", "comets, or lightning dashes"),
                   ("Love / Life", "drags foes in, or heals"),
                   ("The Price", "every wish backfires later")],
    "WITCH": [("Doll Swap", "trades bodies: hits on her hurt you"),
              ("Hex", "3 homing orbs, slow your attack bar"),
              ("Mad Dash", "sprints at you, cackling"),
              ("Toy Curse", "a circle closes in: caught = 2s in a toy box, all your bars stop"),
              ("Body Dealer", "three little dolls toddle after you")],
    "ODE": [("Boulder", "a huge rock that breaks into 5 flying pieces"),
            ("Roll", "rolls around bouncing off walls"),
            ("Thump", "a shockwave ring you can dodge"),
            ("Gentle Giant", "angrier the more he is hurt")],
    "SIREN": [("Sing", "vines grow from the walls"),
              ("Tail Slam", "arena-wide tidal shockwave"),
              ("Flood", "floods the arena every 15s"),
              ("Mermaids", "two mermaids ram every 5s"),
              ("Enraged", "heals 70 once her mermaids are gone")],
}


def _wrap(text, font, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if font.size(t)[0] > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + [cur]


_INFO = {}


def fighter_info(key):
    """HP text + attack speed, read from the real fighter so the journal can never go out of date."""
    if key not in _INFO:
        from .teams import build_team
        t = build_team(key, "LEFT")
        hp = [int(round(f.max_hp)) for f in t.fighters if f.hud]
        txt = f"{hp[0]} each" if len(hp) > 1 and len(set(hp)) == 1 else " + ".join(map(str, hp))
        cd = getattr(t, "cd_max", None) or getattr(getattr(t, "boss", None), "cd_max", None) or next((f.cd_max for f in t.fighters if hasattr(f, "cd_max")), None)
        _INFO[key] = (txt, f"every {cd:.1f}s" if cd else "-")
    return _INFO[key]


class Pages:
    """Drawn instead of the main menu while menu.page is not MAIN. Uses the menu's button helpers."""

    def __init__(self, menu):
        self.menu = menu
        self.mode = None          # stats tab: None = all modes together
        self.key = None           # journal: fighter being read
        self.sure = 0.0           # reset asks twice

    # ---------------------------------------------------------------- input
    def act(self, a):
        m = self.menu
        if a[0] == "PAGE":
            m.page = a[1]
        elif a[0] == "STAGE":
            opts = list(STAGES) + ["RANDOM"]
            cur = SET["stage"] if SET["stage"] in opts else "CLASSIC"
            SET["stage"] = opts[(opts.index(cur) + 1) % len(opts)]
            store.save()
        elif a[0] == "TOGGLE":
            SET[a[1]] = not SET[a[1]]
            store.save()
            if a[1] == "music":
                duck_music(False)
        elif a[0] == "TAB":
            self.mode = a[1]
        elif a[0] == "RESET":
            if self.sure > 0:
                store.reset_stats()
                self.sure = 0.0
            else:
                self.sure = 3.0
        elif a[0] == "READ":
            self.key, m.page = a[1], "ENTRY"
        elif a[0] == "TURN":
            keys = registry.roster_keys()
            self.key = keys[(keys.index(self.key) + a[1]) % len(keys)]

    def back(self):
        self.menu.page = {"SETTINGS": "MAIN", "STATS": "SETTINGS", "JOURNAL": "SETTINGS", "ENTRY": "JOURNAL"}[self.menu.page]

    # ---------------------------------------------------------------- drawing
    def draw(self, surf, dt):
        self.sure = max(0.0, self.sure - dt)
        page = self.menu.page
        title = {"SETTINGS": "SETTINGS", "STATS": "WIN STATS", "JOURNAL": "CHARACTER JOURNAL", "ENTRY": "CHARACTER JOURNAL"}[page]
        draw_outlined_text(surf, fit_font(title, 370, 32, 18), title, (255, 150, 180), INK, (WIDTH // 2 + 20, 42), 3)
        self.menu._button(surf, pygame.Rect(16, 20, 84, 44), "BACK", (255, 160, 185), ("BACK",))
        getattr(self, "_" + page.lower())(surf)

    def _panel(self, surf, r, edge=(226, 214, 234)):
        pygame.draw.rect(surf, (215, 205, 225), r.move(0, 4), border_radius=18)
        pygame.draw.rect(surf, (255, 255, 255), r, border_radius=18)
        pygame.draw.rect(surf, edge, r, 3, border_radius=18)

    def _settings(self, surf):
        b = self.menu._button
        b(surf, pygame.Rect(24, 88, 238, 92), "JOURNAL", (190, 170, 240), ("PAGE", "JOURNAL"), "moves, supers, best partners")
        b(surf, pygame.Rect(278, 88, 238, 92), "WIN STATS", (140, 180, 235), ("PAGE", "STATS"), "who is on top?")
        stage = SET["stage"] if SET["stage"] in STAGES or SET["stage"] == "RANDOM" else "CLASSIC"
        note = "no hazards" if stage == "CLASSIC" else "a new one each match" if stage == "RANDOM" else STAGES[stage]["note"]
        rows = [("STAGE", "Stage", note, None),
                ("events", "Random events", "surprises in the middle of a match", SET["events"]),
                ("music", "Music", "the background songs", SET["music"]),
                ("sfx", "Sound effects", "hits, whooshes, button clicks", SET["sfx"]),
                ("voices", "Voices", "the characters talking and singing", SET["voices"]),
                ("shake", "Screen shake", "the camera kicks on big hits", SET["shake"]),
                ("numbers", "Damage numbers", "and other pop-up words", SET["numbers"]),
                ("calm", "Calm effects", "smaller sparks, no confetti bits on hits", SET["calm"])]
        for i, (k, name, sub, on) in enumerate(rows):
            r = pygame.Rect(24, 204 + i * 92, WIDTH - 48, 80)
            self._panel(surf, r)
            t = get_font(22).render(name, True, INK)
            surf.blit(t, (r.x + 20, r.y + 13))
            t = fit_font(sub, 280, 14, 10, bold=False).render(sub, True, (124, 112, 138))
            surf.blit(t, (r.x + 20, r.y + 46))
            if on is None:
                q = pygame.Rect(r.right - 152, r.y + 16, 134, 48)
                pygame.draw.rect(surf, (150, 205, 150), q, border_radius=24)
                pygame.draw.rect(surf, INK, q, 3, border_radius=24)
                draw_outlined_text(surf, get_font(18), stage.title(), WHITE, INK, q.center, 2)
                self.menu.hits.append((r, ("STAGE",)))
            else:
                q = pygame.Rect(r.right - 104, r.y + 19, 84, 42)
                pygame.draw.rect(surf, (250, 190, 90) if on else GREY, q, border_radius=21)
                pygame.draw.rect(surf, INK, q, 3, border_radius=21)
                kx = q.right - 21 if on else q.x + 21
                pygame.draw.circle(surf, WHITE, (kx, q.centery), 16)
                pygame.draw.circle(surf, INK, (kx, q.centery), 16, 3)
                t = get_font(13).render("ON" if on else "OFF", True, INK)
                surf.blit(t, t.get_rect(center=(q.x + 26 if on else q.right - 28, q.centery)))
                self.menu.hits.append((r, ("TOGGLE", k)))

    def _stats(self, surf):
        for i, (m, lab) in enumerate(((None, "ALL"), ("1v1", "1v1"), ("2v2", "2v2"), ("FFA", "FFA"))):
            on = self.mode == m
            self.menu._button(surf, pygame.Rect(20 + i * 127, 84, 119, 42), lab, (250, 205, 90) if on else (226, 220, 232), ("TAB", m), selected=on)
        box = pygame.Rect(20, 144, WIDTH - 40, 712)
        self._panel(surf, box)
        rows = [(k, *store.tally(k, self.mode)) for k in registry.roster_keys()]
        rows.sort(key=lambda r: (-(r[2] / r[1]) if r[1] else 1, -r[1]))
        f = get_font(12)
        for lab, x in (("FIGHTER", 72), ("WIN RATE", 246), ("WINS / FIGHTS", 400)):
            surf.blit(f.render(lab, True, (150, 138, 164)), (box.x + x - 20, box.y + 12))
        rh = 44.6
        for i, (k, n, w) in enumerate(rows):
            y = box.y + 34 + i * rh
            cy = int(y + rh / 2)
            info = registry.ROSTER[k]
            if i % 2 == 0:
                pygame.draw.rect(surf, (248, 243, 251), (box.x + 8, int(y), box.width - 16, int(rh)), border_radius=10)
            self.menu._portraits(surf, k, box.x + 32, cy, 16, 48)
            t = fit_font(info["name"], 156, 16, 8).render(info["name"], True, INK)
            surf.blit(t, t.get_rect(midleft=(box.x + 58, cy)))
            bar = pygame.Rect(box.x + 226, cy - 9, 110, 18)
            pygame.draw.rect(surf, (232, 226, 238), bar, border_radius=9)
            if n:
                p = w / n
                if p > 0.02:
                    pygame.draw.rect(surf, info["bar_colors"][0], (bar.x, bar.y, max(18, int(bar.width * p)), bar.height), border_radius=9)
                t = get_font(16).render(f"{p * 100:.0f}%", True, INK)
                surf.blit(t, t.get_rect(midleft=(bar.right + 8, cy)))
            txt = f"{w} / {n}" if n else "-"
            t = get_font(15).render(txt, True, (112, 98, 126))
            surf.blit(t, t.get_rect(center=(box.right - 64, cy)))
        self.menu._button(surf, pygame.Rect(WIDTH // 2 - 130, 876, 260, 48), "SURE? TAP AGAIN" if self.sure > 0 else "RESET STATS",
                          (240, 120, 120) if self.sure > 0 else GREY, ("RESET",))

    def _journal(self, surf):
        draw_outlined_text(surf, get_font(15), "tap a fighter to read about them", WHITE, INK, (WIDTH // 2, 92), 2)
        keys = registry.roster_keys()
        cw, ch = 162, 150
        for n, k in enumerate(keys):
            r, c = divmod(n, 3)
            box = pygame.Rect(17 + c * (cw + 10), 116 + r * (ch + 12), cw, ch)
            self._panel(surf, box, registry.ROSTER[k]["bar_colors"][0])
            self.menu._portraits(surf, k, box.centerx, box.y + 60, 40, cw)
            name = registry.ROSTER[k]["name"]
            t = fit_font(name, cw - 14, 17, 9).render(name, True, INK)
            surf.blit(t, t.get_rect(center=(box.centerx, box.bottom - 24)))
            self.menu.hits.append((box, ("READ", k)))

    def _entry(self, surf):
        k = self.key
        info = registry.ROSTER[k]
        col = info["bar_colors"][0]
        soft = tuple(int(v + (255 - v) * 0.72) for v in col[:3])
        # who
        top = pygame.Rect(20, 84, WIDTH - 40, 176)
        self._panel(surf, top, col)
        pygame.draw.rect(surf, soft, (top.x + 8, top.y + 8, 176, top.height - 16), border_radius=14)
        self.menu._portraits(surf, k, top.x + 96, top.centery, 58, 176)
        name = info["name"]
        t = fit_font(name, 276, 28, 13).render(name, True, INK)
        surf.blit(t, (top.x + 202, top.y + 16))
        hp, cd = fighter_info(k)
        n, w = store.tally(k)
        for i, (lab, val) in enumerate((("HP", hp), ("ATTACKS", cd), ("RECORD", f"{w} wins in {n}  ({100 * w / n:.0f}%)" if n else "no fights yet"))):
            y = top.y + 62 + i * 34
            t = get_font(12).render(lab, True, (150, 138, 164))
            surf.blit(t, (top.x + 202, y + 4))
            surf.blit(fit_font(val, 196, 18, 10).render(val, True, INK), (top.x + 274, y))
        # moves
        moves = MOVES.get(k, [])
        partner = partners(k)
        ph = 40 + 52 * len(partner)
        box = pygame.Rect(20, 276, WIDTH - 40, 340)
        self._panel(surf, box)
        rh = min(76, (box.height - 20) // max(1, len(moves)))
        for i, (nm, ds) in enumerate(moves):
            y = box.y + 12 + i * rh
            if i:
                pygame.draw.line(surf, (236, 228, 242), (box.x + 18, y - 1), (box.right - 18, y - 1), 2)
            t = fit_font(nm, 160, 18, 11).render(nm, True, tuple(int(v * 0.62) for v in col[:3]))
            surf.blit(t, t.get_rect(midleft=(box.x + 20, y + rh // 2)))
            f = get_font(16, bold=False)
            ls = _wrap(ds, f, 288)
            for j, ln in enumerate(ls):
                t = f.render(ln, True, INK)
                surf.blit(t, t.get_rect(midleft=(box.x + 192, y + rh // 2 + int((j - (len(ls) - 1) / 2) * 21))))
        # super
        sp = pygame.Rect(20, 632, WIDTH - 40, 88)
        self._panel(surf, sp, DEKATSUYO_GOLD)
        cls = SUPERS[k]
        surf.blit(get_font(13).render("SUPER", True, (226, 140, 40)), (sp.x + 20, sp.y + 12))
        surf.blit(fit_font(cls.title, 456, 23, 12).render(cls.title, True, INK), (sp.x + 20, sp.y + 28))
        t = fit_font(cls.tag, 456, 14, 9, bold=False).render(cls.tag, True, (124, 112, 138))
        surf.blit(t, (sp.x + 20, sp.y + 60))
        # partners
        pp = pygame.Rect(20, 736, WIDTH - 40, ph)
        self._panel(surf, pp, (140, 180, 235))
        surf.blit(get_font(13).render("2v2 TIP: TEAM COMBO WITH...", True, (90, 130, 200)), (pp.x + 20, pp.y + 11))
        for i, (other, c) in enumerate(partner):
            y = pp.y + 56 + i * 52
            self.menu._portraits(surf, other, pp.x + 50, y, 20, 72)
            nm = registry.ROSTER[other]["name"]
            surf.blit(fit_font(nm, 380, 18, 11).render(nm, True, INK), (pp.x + 92, y - 20))
            surf.blit(fit_font(c.title, 380, 15, 10).render(c.title, True, (226, 140, 40)), (pp.x + 92, y + 2))
        self.menu._button(surf, pygame.Rect(20, 894, 150, 46), "PREV", (190, 170, 240), ("TURN", -1))
        self.menu._button(surf, pygame.Rect(WIDTH - 170, 894, 150, 46), "NEXT", (190, 170, 240), ("TURN", 1))
