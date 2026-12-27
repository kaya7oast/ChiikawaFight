"""
Character select screen.
Tap a slot (it glows), then tap a fighter to put them in it. Then FIGHT!
Settings, stats and the journal live behind the gear (pages.py).
"""
import math
import random

import pygame

from .config import WIDTH, WHITE, DARK_SLATE, DEKATSUYO_GOLD
from .fonts import get_font, fit_font
from .drawing import draw_ball_avatar, draw_outlined_text
from . import registry
from .audio import SFX_CLICK
from .combos import combo_for
from .pages import Pages

INK = (78, 66, 92)
SIDE_COL = {"LEFT": (255, 150, 180), "RIGHT": (120, 165, 230)}
MODES = (("1v1", (255, 160, 185)), ("2v2", (140, 180, 235)), ("FFA", (166, 212, 140)), ("RAID", (236, 110, 110)), ("CUP", (250, 205, 90)))


class SelectMenu:
    def __init__(self):
        keys = registry.roster_keys()
        self.kind = "1v1"   # 1v1 / 2v2 / FFA (4-6, everyone for themselves) / RAID (3 vs 1 giant boss) / CUP (8-fighter knockout)
        pick = random.sample(keys, 6) if len(keys) >= 6 else (keys * 6)[:6]
        self.slots = {"LEFT": pick[:3], "RIGHT": pick[3:]}
        self.slots["FFA"] = random.sample(keys, 6)
        self.ffa_n = 4
        self.page = "MAIN"        # MAIN / SETTINGS / STATS / JOURNAL / ENTRY
        self.pages = Pages(self)
        self.active = ("LEFT", 0)
        self.hits = []      # (rect, action) built each draw
        self.flash = {}     # action -> timer

    # ---------- what the game reads ----------
    def count(self, side):
        if self.kind == "FFA" or side == "FFA":
            return self.ffa_n if self.kind == side else 0
        return {"1v1": 1, "2v2": 2, "RAID": 3 if side == "LEFT" else 1, "CUP": 1}[self.kind]

    def picks(self, side):
        return self.slots[side][: self.count(side)]

    def randomize(self):
        keys = registry.roster_keys()
        for side in self.slots:
            self.slots[side] = random.sample(keys, 6 if side == "FFA" else 3)

    def cycle(self, side):
        """Keyboard 1 / 2: step the first fighter of a side through the roster."""
        keys = registry.roster_keys()
        cur = self.slots[side][0]
        self.slots[side][0] = keys[(keys.index(cur) + 1) % len(keys)]

    # ---------- input ----------
    def _slot_order(self):
        if self.kind == "FFA":
            return [("FFA", i) for i in range(self.ffa_n)]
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
                    self.active = self._slot_order()[0]
            elif kind == "BACK":
                self.pages.back()
            elif kind == "COUNT":
                self.ffa_n = max(4, min(6, self.ffa_n + action[1]))
                if self.active not in self._slot_order():
                    self.active = ("FFA", 0)
            elif kind == "SLOT":
                self.active = (action[1], action[2])
            elif kind == "PICK":
                side, i = self.active
                self.slots[side][i] = action[1]
                order = self._slot_order()
                self.active = order[(order.index(self.active) + 1) % len(order)]
            elif kind == "RANDOM":
                self.randomize()
            elif kind == "FIGHT":
                return "FIGHT"
            else:
                self.pages.act(action)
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

    def _portraits(self, surf, key, cx, cy, r, width=999):
        ps = registry.ROSTER[key]["portraits"]
        if len(ps) >= 4:                      # squads: a little row of four, kept inside its card
            r = min(r, int(width / 4.1))
            for i, p in enumerate(ps[:4]):
                draw_ball_avatar(surf, p, cx + int((i - 1.5) * r * 0.86), cy + (4 if i in (0, 3) else -4), int(r * 0.62))
            return
        ps = ps[:2]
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

        if self.page != "MAIN":
            self.pages.draw(surf, dt)
            return
        draw_outlined_text(surf, get_font(27), "CHOOSE YOUR FIGHTERS", (255, 150, 180), INK, (WIDTH // 2 - 22, 36), 2)
        self._gear(surf, pygame.Rect(WIDTH - 62, 12, 48, 46))

        # mode buttons
        for i, (m, col) in enumerate(MODES):
            rect = pygame.Rect(13 + i * 104, 68, 98, 42)
            on = self.kind == m
            self._button(surf, rect, m, col if on else (226, 220, 232), ("MODE", m), selected=on)

        # slots
        top = 126
        if self.kind == "FFA":
            self._ffa_slots(surf, top)
        for side, x0 in (("LEFT", 20), ("RIGHT", WIDTH // 2 + 20)) if self.kind != "FFA" else ():
            panel = pygame.Rect(x0, top, WIDTH // 2 - 40, 132)
            boss, cup = self.kind == "RAID" and side == "RIGHT", self.kind == "CUP" and side == "RIGHT"
            pygame.draw.rect(surf, (255, 236, 236) if boss else (255, 255, 255), panel, border_radius=16)
            pygame.draw.rect(surf, (226, 84, 84) if boss else SIDE_COL[side], panel, 3, border_radius=16)
            title = "GIANT BOSS" if boss else "7 CHALLENGERS" if cup else "YOUR CHAMPION" if self.kind == "CUP" else side
            lbl = get_font(13).render(title, True, (206, 70, 70) if boss else SIDE_COL[side])
            surf.blit(lbl, (panel.x + 10, panel.y + 6))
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
                self._portraits(surf, key, rect.centerx, rect.y + 36, {1: 34 if boss else 27, 2: 22, 3: 17}[cnt], w)
                name = registry.ROSTER[key]["name"]
                f = fit_font(name, rect.width - 8, 15, 7)
                t = f.render(name, True, INK)
                surf.blit(t, t.get_rect(center=(rect.centerx, rect.bottom - 14)))
                self.hits.append((rect, ("SLOT", side, i)))
        if self.kind != "FFA":
            pygame.draw.circle(surf, DARK_SLATE, (WIDTH // 2, top + 66), 20)
            pygame.draw.circle(surf, DEKATSUYO_GOLD, (WIDTH // 2, top + 66), 20, 3)
            draw_outlined_text(surf, get_font(15), "VS", WHITE, DARK_SLATE, (WIDTH // 2, top + 66), 1)
        hint = {"1v1": "tap a fighter to fill the glowing slot", "2v2": "two per side. some pairs have a TEAM COMBO!",
                "FFA": "everyone for themselves, last one standing wins",
                "RAID": "three little guys vs one GIANT boss", "CUP": "eight fighters, one trophy. pick your champion"}[self.kind]
        combos = [(sd, combo_for(*self.picks(sd))) for sd in ("LEFT", "RIGHT")] if self.kind == "2v2" else []
        if any(c for _, c in combos):
            for (sd, c), x in zip(combos, (132, WIDTH - 132)):
                if c:
                    r = pygame.Rect(0, 0, 226, 26)
                    r.center = (x, top + 150)
                    pygame.draw.rect(surf, DEKATSUYO_GOLD, r, border_radius=13)
                    pygame.draw.rect(surf, INK, r, 2, border_radius=13)
                    txt = "COMBO: " + c.title
                    t = fit_font(txt, 206, 14, 9).render(txt, True, INK)
                    surf.blit(t, t.get_rect(center=r.center))
        else:
            draw_outlined_text(surf, get_font(14), hint, WHITE, INK, (WIDTH // 2, top + 150), 2)

        # roster grid
        keys = registry.roster_keys()
        cols, cw, ch, gx, gy = 4, 122, 126, 8, 11
        x_start = (WIDTH - (cols * cw + (cols - 1) * gx)) // 2
        y_start = top + 174
        for n, key in enumerate(keys):
            r, c = divmod(n, cols)
            rect = pygame.Rect(x_start + c * (cw + gx), y_start + r * (ch + gy), cw, ch)
            chosen = key in self.picks("LEFT") + self.picks("FFA") or (self.kind != "CUP" and key in self.picks("RIGHT"))
            down = str(("PICK", key)) in self.flash
            rr = rect.move(0, 3 if down else 0)
            pygame.draw.rect(surf, (215, 205, 225), rect.move(0, 4), border_radius=14)
            pygame.draw.rect(surf, (255, 255, 255), rr, border_radius=14)
            col = registry.ROSTER[key]["bar_colors"][0]
            pygame.draw.rect(surf, col, rr, 4 if chosen else 2, border_radius=14)
            self._portraits(surf, key, rr.centerx, rr.y + 52, 34, cw)
            name = registry.ROSTER[key]["name"]
            f = fit_font(name, cw - 10, 15, 8)
            t = f.render(name, True, INK)
            surf.blit(t, t.get_rect(center=(rr.centerx, rr.bottom - 15)))
            self.hits.append((rect, ("PICK", key)))

        # bottom buttons
        by = y_start + (len(keys) + cols - 1) // cols * (ch + gy) + 14
        self._button(surf, pygame.Rect(20, by, 170, 64), "RANDOM", (190, 170, 240), ("RANDOM",), "surprise me")
        self._button(surf, pygame.Rect(206, by, WIDTH - 226, 64), "FIGHT!", (250, 205, 90), ("FIGHT",), "start the match")

    def _gear(self, surf, r):
        down = str(("PAGE", "SETTINGS")) in self.flash
        q = r.move(0, 3 if down else 0)
        if not down:
            pygame.draw.rect(surf, (90, 76, 104), r.move(0, 4), border_radius=14)
        pygame.draw.rect(surf, (244, 238, 248), q, border_radius=14)
        pygame.draw.rect(surf, INK, q, 3, border_radius=14)
        cx, cy = q.center
        for i in range(8):
            a = i * math.tau / 8
            pygame.draw.line(surf, INK, (cx, cy), (cx + math.cos(a) * 15, cy + math.sin(a) * 15), 7)
        pygame.draw.circle(surf, INK, (cx, cy), 11)
        pygame.draw.circle(surf, (244, 238, 248), (cx, cy), 5)
        self.hits.append((r, ("PAGE", "SETTINGS")))

    def _ffa_slots(self, surf, top):
        panel = pygame.Rect(20, top, WIDTH - 40, 132)
        pygame.draw.rect(surf, WHITE, panel, border_radius=16)
        pygame.draw.rect(surf, (146, 196, 120), panel, 3, border_radius=16)
        surf.blit(get_font(13).render(f"{self.ffa_n} FIGHTERS", True, (110, 166, 84)), (panel.x + 12, panel.y + 6))
        for lab, d, x in (("-", -1, panel.right - 82), ("+", 1, panel.right - 42)):
            b = pygame.Rect(x, panel.y + 4, 34, 22)
            on = 4 <= self.ffa_n + d <= 6
            pygame.draw.rect(surf, (166, 212, 140) if on else (226, 220, 232), b, border_radius=11)
            pygame.draw.rect(surf, INK, b, 2, border_radius=11)
            t = get_font(16).render(lab, True, INK)
            surf.blit(t, t.get_rect(center=b.center))
            self.hits.append((b.inflate(6, 8), ("COUNT", d)))
        n = self.ffa_n
        w = (panel.width - 16 - 6 * (n - 1)) // n
        for i in range(n):
            key = self.slots["FFA"][i]
            rect = pygame.Rect(panel.x + 8 + i * (w + 6), panel.y + 30, w, panel.height - 38)
            active = self.active == ("FFA", i)
            pygame.draw.rect(surf, (255, 246, 210) if active else (248, 244, 250), rect, border_radius=12)
            pygame.draw.rect(surf, DEKATSUYO_GOLD if active else (225, 215, 232), rect, 4 if active else 2, border_radius=12)
            self._portraits(surf, key, rect.centerx, rect.y + 36, {4: 27, 5: 24, 6: 20}[n], w)
            name = registry.ROSTER[key]["name"]
            t = fit_font(name, rect.width - 8, 14, 7).render(name, True, INK)
            surf.blit(t, t.get_rect(center=(rect.centerx, rect.bottom - 14)))
            self.hits.append((rect, ("SLOT", "FFA", i)))
