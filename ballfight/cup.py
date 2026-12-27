"""CUP mode: 8 fighters, 3 rounds, one trophy."""
import math
import random

import pygame

from . import registry
from .config import WIDTH, HEIGHT, WHITE
from .drawing import draw_ball_avatar, draw_outlined_text
from .fonts import get_font, fit_font
from .stages import star_poly

INK = (58, 46, 76)
GOLD = (255, 208, 92)
X = [62, 196, 326, 448]
Y0, DY = 150, 84


class Cup:
    def __init__(self, champion):
        rest = [k for k in registry.roster_keys() if k != champion]
        random.shuffle(rest)
        field = [champion] + rest[:7]
        random.shuffle(field)
        self.champion = champion
        self.rounds = [field, [], [], []]
        self.t = 0.0

    @property
    def round(self):
        return next((r for r in range(3) if len(self.rounds[r + 1]) < len(self.rounds[r]) // 2), 3)

    @property
    def over(self):
        return bool(self.rounds[3])

    def match(self):
        r = self.round
        i = len(self.rounds[r + 1])
        return self.rounds[r][i * 2], self.rounds[r][i * 2 + 1]

    def report(self, winner_key):
        self.rounds[self.round + 1].append(winner_key)

    def _pos(self, r, i):
        span = DY * 2 ** r
        return X[r], int(Y0 + span * i + (span - DY) / 2)

    def draw(self, surf, dt):
        self.t += dt
        title = "CHAMPION!" if self.over else ["QUARTER-FINALS", "SEMI-FINALS", "GRAND FINAL"][self.round]
        draw_outlined_text(surf, get_font(38), title, GOLD, INK, (WIDTH // 2, 58), 4)
        panel = pygame.Surface((WIDTH - 24, 8 * DY + 24))
        panel.fill((38, 30, 62))
        panel.set_alpha(170)
        surf.blit(panel, (12, Y0 - DY // 2 - 12))
        cur = None if self.over else (self.round, len(self.rounds[self.round + 1]))
        for r in range(3):
            for m in range(len(self.rounds[0]) // 2 ** (r + 1)):
                (x1, y1), (_, y2), (x3, y3) = self._pos(r, m * 2), self._pos(r, m * 2 + 1), self._pos(r + 1, m)
                hot = cur == (r, m)
                win = self.rounds[r + 1][m] if m < len(self.rounds[r + 1]) else None
                mid = (x1 + x3) // 2 + 6
                for y, k in ((y1, m * 2), (y2, m * 2 + 1)):
                    c = (GOLD if int(self.t * 5) % 2 else WHITE) if hot else (120, 108, 150)
                    if win and self.rounds[r][k] == win:
                        c = GOLD
                    pygame.draw.lines(surf, c, False, [(x1 + 30, y), (mid, y), (mid, y3), (x3 - 30, y3)], 4)
        for r in range(4):
            for i in range(len(self.rounds[0]) // 2 ** r):
                x, y = self._pos(r, i)
                have = i < len(self.rounds[r])
                key = self.rounds[r][i] if have else None
                out = have and r < 3 and i // 2 < len(self.rounds[r + 1]) and self.rounds[r + 1][i // 2] != key
                R = 40 if r == 3 else 30
                hot = cur is not None and r == cur[0] and i // 2 == cur[1]
                pygame.draw.circle(surf, (255, 250, 240) if have else (70, 58, 98), (x, y), R)
                pygame.draw.circle(surf, GOLD if hot or r == 3 else (150, 136, 180), (x, y), R, 4)
                if have:
                    bob = int(abs(math.sin(self.t * 5)) * 7) if hot or r == 3 else 0
                    ps = registry.ROSTER[key]["portraits"]
                    if key in ("DUO", "PAJAMA", "GOBLIN"):
                        draw_ball_avatar(surf, ps[1], x + 11, y - bob, 15)
                        draw_ball_avatar(surf, ps[0], x - 11, y - bob, 15)
                    else:
                        draw_ball_avatar(surf, ps[0], x, y - bob, 32 if r == 3 else 22)
                    if key == self.champion:
                        star_poly(surf, x + R - 5, y - R + 7, 12, GOLD, 0, INK)   # your pick
                    if out:
                        s = pygame.Surface((R * 2, R * 2), pygame.SRCALPHA)
                        pygame.draw.circle(s, (38, 30, 62, 165), (R, R), R)
                        surf.blit(s, (x - R, y - R))
                else:
                    draw_outlined_text(surf, get_font(22), "?", (150, 136, 180), INK, (x, y), 1)
        y = 872
        if self.over:
            n = registry.ROSTER[self.rounds[3][0]]["name"] + " takes the cup!"
        else:
            a, b = (registry.ROSTER[k]["name"] for k in self.match())
            n = f"{a}  vs  {b}"
        draw_outlined_text(surf, fit_font(n, WIDTH - 40, 28, 14), n, WHITE, INK, (WIDTH // 2, y), 3)
        draw_outlined_text(surf, get_font(16), "tap to go back" if self.over else "tap to start the match", GOLD, INK, (WIDTH // 2, y + 34 + int(math.sin(self.t * 4) * 3)), 2)
