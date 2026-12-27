"""
Character select screen.
Tap a slot (it glows), then tap a fighter to put them in it. 1v1 or 2v2. Then FIGHT!
"""
import random

import pygame

from .config import WIDTH, WHITE, DARK_SLATE, DEKATSUYO_GOLD
from .fonts import get_font, fit_font
from .drawing import draw_ball_avatar, draw_outlined_text
from . import registry
from .audio import SFX_CLICK, SETTINGS, toggle_mute
from .profile import rank, STAKE
from .stages import STAGES

INK = (78, 66, 92)
SIDE_COL = {"LEFT": (255, 150, 180), "RIGHT": (120, 165, 230)}


class SelectMenu:
    def __init__(self):
        keys = registry.roster_keys()
        self.kind = "1v1"   # 1v1 / 2v2 / RAID (3 vs 1 giant boss) / CUP (8-fighter knockout)
        pick = random.sample(keys, 6) if len(keys) >= 6 else (keys * 6)[:6]
        self.slots = {"LEFT": pick[:3], "RIGHT": pick[3:]}
        self.stage = "RANDOM"
        self.cheer = None   # "LEFT" / "RIGHT": who you're rooting for
        self.save = {"coins": 0, "streak": 0}
        self.active = ("LEFT", 0)
        self.hits = []      # (rect, action) built each draw
        self.flash = {}     # action -> timer
        self.intro_on = True  # play the character cut-in + demo before each match

    # ---------- what the game reads ----------
    def count(self, side):
        return {"1v1": 1, "2v2": 2, "RAID": 3 if side == "LEFT" else 1, "CUP": 1}[self.kind]

    def picks(self, side):
        return self.slots[side][: self.count(side)]

    def randomize(self):
        keys = registry.roster_keys()
        for side in self.slots:
            self.slots[side] = random.sample(keys, 3)

    def cycle(self, side):
        """Keyboard 1 / 2: step the first fighter of a side through the roster."""
        keys = registry.roster_keys()
        cur = self.slots[side][0]
        self.slots[side][0] = keys[(keys.index(cur) + 1) % len(keys)]

    # ---------- input ----------
    def _slot_order(self):
        order = []
        for i in range(3):
            order += [(s, i) for s in ("LEFT", "RIGHT") if i < self.count(s) and not (self.kind == "CUP" and s == "RIGHT")]
        return order

    def click(self, pos):
        """Returns "FIGHT" when the player starts the match."""
        for rect, action in self.hits:
            if not rect.collidepoint(pos):
                continue
            self.flash[str(action)] = 0.15
            SFX_CLICK.play()
            kind = action[0]
            if kind == "MODE":
                self.kind = action[1]
                if self.active not in self._slot_order():
                    self.active = ("LEFT", 0)
            elif kind == "SLOT":
                self.active = (action[1], action[2])
            elif kind == "PICK":
                side, i = self.active
                self.slots[side][i] = action[1]
                order = self._slot_order()
                self.active = order[(order.index(self.active) + 1) % len(order)]
            elif kind == "RANDOM":
                self.randomize()
            elif kind == "STAGE":
                opts = ["RANDOM"] + list(STAGES)
                self.stage = opts[(opts.index(self.stage) + 1) % len(opts)]
            elif kind == "CHEER":
                self.cheer = {None: "LEFT", "LEFT": "RIGHT", "RIGHT": None}[self.cheer]
                if self.kind == "CUP" and self.cheer == "RIGHT":
                    self.cheer = None
            elif kind == "MUTE":
                toggle_mute()
            elif kind == "INTRO":
                self.intro_on = not self.intro_on
            elif kind == "FIGHT":
                return "FIGHT"
            return None
        return None

    # ---------- drawing ----------
    def _button(self, surf, rect, text, col, action, small=None, selected=False):
        down = str(action) in self.flash
        r = rect.move(0, 3 if down else 0)
        if not down:
            pygame.draw.rect(surf, (90, 76, 104), rect.move(0, 4), border_radius=14)
        pygame.draw.rect(surf, col, r, border_radius=14)
        pygame.draw.rect(surf, (255, 255, 255), (r.x + 6, r.y + 4, r.width - 12, 8), border_radius=5)
        pygame.draw.rect(surf, WHITE if selected else INK, r, 4 if selected else 3, border_radius=14)
        draw_outlined_text(surf, get_font(19), text, WHITE, INK, (r.centerx, r.centery - (6 if small else 0)), 2)
        if small:
            t = get_font(11).render(small, True, INK)
            surf.blit(t, t.get_rect(center=(r.centerx, r.centery + 14)))
        self.hits.append((rect, action))

    def _tile(self, surf, rect, small, big, col, action, heart=None):
        down = str(action) in self.flash
        r = rect.move(0, 3 if down else 0)
        pygame.draw.rect(surf, (90, 76, 104), rect.move(0, 4), border_radius=14)
        pygame.draw.rect(surf, col, r, border_radius=14)
        pygame.draw.rect(surf, INK, r, 3, border_radius=14)
        t = get_font(11).render(small, True, INK)
        surf.blit(t, t.get_rect(center=(r.centerx, r.y + 14)))
        draw_outlined_text(surf, fit_font(big, r.width - 20, 18, 10), big, WHITE, INK, (r.centerx, r.y + 34), 2)
        self.hits.append((rect, action))

    def _portraits(self, surf, key, cx, cy, r):
        ps = registry.ROSTER[key]["portraits"][:2]
        if len(ps) == 1:
            draw_ball_avatar(surf, ps[0], cx, cy, r)
        else:
            draw_ball_avatar(surf, ps[0], cx - int(r * 0.55), cy, int(r * 0.8))
            draw_ball_avatar(surf, ps[1], cx + int(r * 0.55), cy, int(r * 0.8))

    def draw(self, surf, dt):
        self.hits = []
        for k in list(self.flash):
            self.flash[k] -= dt
            if self.flash[k] <= 0:
                del self.flash[k]

        draw_outlined_text(surf, get_font(28), "CHOOSE YOUR FIGHTERS", (255, 150, 180), INK, (WIDTH // 2, 38), 2)

        # mode buttons
        for i, (m, col) in enumerate((("1v1", (255, 160, 185)), ("2v2", (140, 180, 235)), ("RAID", (236, 110, 110)), ("CUP", (250, 205, 90)))):
            rect = pygame.Rect(12 + i * 97, 66, 90, 40)
            on = self.kind == m
            self._button(surf, rect, m, col if on else (226, 220, 232), ("MODE", m), selected=on)

        # intro demo toggle (top-right pill)
        tr = pygame.Rect(WIDTH - 124, 70, 112, 32)
        on = self.intro_on
        pygame.draw.rect(surf, (250, 205, 90) if on else (225, 218, 232), tr, border_radius=16)
        pygame.draw.rect(surf, INK, tr, 2, border_radius=16)
        knob_x = tr.right - 16 if on else tr.x + 16
        pygame.draw.circle(surf, WHITE, (knob_x, tr.centery), 11)
        pygame.draw.circle(surf, INK, (knob_x, tr.centery), 11, 2)
        lbl = get_font(12).render("INTRO ON" if on else "INTRO OFF", True, INK)
        surf.blit(lbl, lbl.get_rect(center=(tr.centerx + (-10 if on else 10), tr.centery)))
        self.hits.append((tr, ("INTRO",)))

        # slots
        top = 122
        for side, x0 in (("LEFT", 20), ("RIGHT", WIDTH // 2 + 20)):
            panel = pygame.Rect(x0, top, WIDTH // 2 - 40, 132)
            boss, cup = self.kind == "RAID" and side == "RIGHT", self.kind == "CUP" and side == "RIGHT"
            pygame.draw.rect(surf, (255, 236, 236) if boss else (255, 255, 255), panel, border_radius=16)
            pygame.draw.rect(surf, (226, 84, 84) if boss else SIDE_COL[side], panel, 3, border_radius=16)
            title = "GIANT BOSS" if boss else "7 CHALLENGERS" if cup else "YOUR CHAMPION" if self.kind == "CUP" else side
            lbl = get_font(13).render(title, True, (206, 70, 70) if boss else SIDE_COL[side])
            surf.blit(lbl, (panel.x + 10, panel.y + 6))
            if self.cheer == side:
                draw_heart(surf, panel.right - 18, panel.y + 15, 8)
            if cup:
                q = get_font(54).render("? ? ?", True, (190, 206, 236))
                surf.blit(q, q.get_rect(center=(panel.centerx, panel.centery + 4)))
                t = get_font(12, bold=False).render("drawn at random", True, (120, 110, 135))
                surf.blit(t, t.get_rect(center=(panel.centerx, panel.bottom - 18)))
                continue
            cnt = self.count(side)
            w = (panel.width - 16 - 6 * (cnt - 1)) // cnt
            for i in range(cnt):
                key = self.slots[side][i]
                rect = pygame.Rect(panel.x + 8 + i * (w + 6), panel.y + 26, w, panel.height - 34)
                active = self.active == (side, i)
                pygame.draw.rect(surf, (255, 246, 210) if active else (248, 244, 250), rect, border_radius=12)
                pygame.draw.rect(surf, DEKATSUYO_GOLD if active else (225, 215, 232), rect, 4 if active else 2, border_radius=12)
                self._portraits(surf, key, rect.centerx, rect.y + 36, {1: 34 if boss else 27, 2: 22, 3: 17}[cnt])
                name = registry.ROSTER[key]["name"]
                f = fit_font(name, rect.width - 8, 15, 7)
                t = f.render(name, True, INK)
                surf.blit(t, t.get_rect(center=(rect.centerx, rect.bottom - 14)))
                self.hits.append((rect, ("SLOT", side, i)))
        pygame.draw.circle(surf, DARK_SLATE, (WIDTH // 2, top + 66), 20)
        pygame.draw.circle(surf, DEKATSUYO_GOLD, (WIDTH // 2, top + 66), 20, 3)
        draw_outlined_text(surf, get_font(15), "VS", WHITE, DARK_SLATE, (WIDTH // 2, top + 66), 1)
        hint = {"1v1": "tap a fighter to fill the glowing slot", "2v2": "two per side - tap a slot, then a fighter",
                "RAID": "three little guys vs one GIANT boss", "CUP": "eight fighters, one trophy - pick your champion"}[self.kind]
        draw_outlined_text(surf, get_font(13), hint, WHITE, INK, (WIDTH // 2, top + 148), 2)

        # roster grid
        keys = registry.roster_keys()
        cols, cw, ch, gx, gy = 3, 160, 112, 10, 10
        x_start = (WIDTH - (cols * cw + (cols - 1) * gx)) // 2
        y_start = top + 166
        for n, key in enumerate(keys):
            r, c = divmod(n, cols)
            rect = pygame.Rect(x_start + c * (cw + gx), y_start + r * (ch + gy), cw, ch)
            chosen = key in self.picks("LEFT") or (self.kind != "CUP" and key in self.picks("RIGHT"))
            down = str(("PICK", key)) in self.flash
            rr = rect.move(0, 3 if down else 0)
            pygame.draw.rect(surf, (60, 40, 80, 40) if False else (215, 205, 225), rect.move(0, 4), border_radius=14)
            pygame.draw.rect(surf, (255, 255, 255), rr, border_radius=14)
            col = registry.ROSTER[key]["bar_colors"][0]
            pygame.draw.rect(surf, col, rr, 4 if chosen else 2, border_radius=14)
            self._portraits(surf, key, rr.centerx, rr.y + 46, 30)
            name = registry.ROSTER[key]["name"]
            f = fit_font(name, cw - 12, 15, 9)
            t = f.render(name, True, INK)
            surf.blit(t, t.get_rect(center=(rr.centerx, rr.bottom - 17)))
            self.hits.append((rect, ("PICK", key)))

        # stage / cheer / sound tiles in the free corner of the grid
        yy = y_start + 3 * (ch + gy)
        x2 = x_start + cw + gx
        self._tile(surf, pygame.Rect(x2, yy, 160, 52), "STAGE", self.stage.title(), (150, 205, 150), ("STAGE",))
        who = {None: "nobody", "LEFT": "my champion" if self.kind == "CUP" else "left side", "RIGHT": "right side"}[self.cheer]
        self._tile(surf, pygame.Rect(x2 + 170, yy, 160, 52), f"CHEER ({STAKE} coins)", who, (255, 158, 184), ("CHEER",), heart=self.cheer)
        self._tile(surf, pygame.Rect(x2, yy + 60, 104, 52), "SOUND", "off" if SETTINGS["mute"] else "on", (170, 180, 236), ("MUTE",))
        r = pygame.Rect(x2 + 114, yy + 60, 216, 52)
        pygame.draw.rect(surf, (74, 58, 92), r, border_radius=14)
        pygame.draw.circle(surf, (255, 206, 72), (r.x + 26, r.centery), 15)
        pygame.draw.circle(surf, (180, 120, 40), (r.x + 26, r.centery), 15, 3)
        t = get_font(20).render(str(self.save["coins"]), True, (255, 226, 130))
        surf.blit(t, (r.x + 50, r.y + 5))
        t = fit_font(rank(self.save), 158, 13, 9, bold=False).render(rank(self.save), True, (226, 214, 240))
        surf.blit(t, (r.x + 50, r.y + 29))

        # bottom buttons
        rows = (len(keys) + cols - 1) // cols
        by = max(y_start + rows * (ch + gy) + 6, 846)
        self._button(surf, pygame.Rect(20, by, 170, 64), "RANDOM", (190, 170, 240), ("RANDOM",), "surprise me")
        self._button(surf, pygame.Rect(206, by, WIDTH - 226, 64), "FIGHT!", (250, 205, 90), ("FIGHT",), "start the match")


def draw_heart(surf, x, y, r, col=(255, 96, 134)):
    for c, k in ((INK, 2), (col, 0)):
        q = r + k
        pygame.draw.circle(surf, c, (x - r // 2, y - r // 3), q // 2 + 1)
        pygame.draw.circle(surf, c, (x + r // 2, y - r // 3), q // 2 + 1)
        pygame.draw.polygon(surf, c, [(x - q, y - r // 6), (x + q, y - r // 6), (x, y + q)])
