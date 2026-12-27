"""Team cards, HP bars, VS badge, free-for-all HUD, results, footer."""
import math
import random

import pygame

from .config import WIDTH, ARENA_RECT, WHITE, DARK_SLATE, HP_GREEN, HP_GREEN_SHINE, DEKATSUYO_GOLD
from .fonts import get_font, fit_font
from .juice import RAINBOW, name_of
from .combos import PARTNER_NEEDS, combo_for
from .stages import star_poly
from .drawing import draw_ball_avatar, draw_outlined_text, draw_gradient_bar

CARD_W = 200
CARD_TOP = 26
CARD_H = 160
INK = (78, 66, 92)
TRAIL = (255, 120, 120)
HP_LOW = (240, 110, 95)
HP_MID = (245, 196, 80)


def card_rect(side):
    x = ARENA_RECT.left if side == "LEFT" else ARENA_RECT.right - CARD_W
    return pygame.Rect(x, CARD_TOP, CARD_W, CARD_H)


_PANEL_CACHE = {}


def _panel(surf, rect, accent):
    """Card background; built once per size/colour then reused (much faster in the browser)."""
    key = (rect.size, tuple(accent))
    if key not in _PANEL_CACHE:
        w, h = rect.size
        p = pygame.Surface((w, h + 5), pygame.SRCALPHA)
        pygame.draw.rect(p, (60, 40, 80, 40), (0, 5, w, h), border_radius=16)
        body = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(body, (255, 255, 255, 225), body.get_rect(), border_radius=16)
        p.blit(body, (0, 0))
        pygame.draw.rect(p, accent, (14, 0, w - 28, 5), border_bottom_left_radius=4, border_bottom_right_radius=4)
        pygame.draw.rect(p, (235, 225, 240), (0, 0, w, h), 2, border_radius=16)
        _PANEL_CACHE[key] = p
    surf.blit(_PANEL_CACHE[key], rect.topleft)


def _hp_color(ratio):
    if ratio > 0.5:
        return HP_GREEN, HP_GREEN_SHINE
    if ratio > 0.25:
        return HP_MID, (252, 222, 140)
    return HP_LOW, (250, 160, 150)


def _hp_bar(surf, rect, hero, dt, font):
    # lagging "damage trail" so hits are readable
    trail = getattr(hero, "_ui_trail", hero.hp)
    if trail > hero.hp:
        trail = max(hero.hp, trail - max(20.0, (trail - hero.hp) * 2.5) * dt)
    else:
        trail = hero.hp
    hero._ui_trail = trail

    pygame.draw.rect(surf, DARK_SLATE, rect, border_radius=rect.height // 2)
    inner = rect.inflate(-4, -4)
    tw = int(inner.width * trail / hero.max_hp)
    if tw > 0:
        pygame.draw.rect(surf, TRAIL, (inner.x, inner.y, tw, inner.height), border_radius=inner.height // 2)
    ratio = hero.hp / hero.max_hp
    fw = int(inner.width * ratio)
    if fw > 0:
        base, shine = _hp_color(ratio)
        pygame.draw.rect(surf, base, (inner.x, inner.y, fw, inner.height), border_radius=inner.height // 2)
        pygame.draw.rect(surf, shine, (inner.x + 3, inner.y + 2, max(0, fw - 6), max(2, inner.height // 3)), border_radius=3)
    if font is None:
        return
    draw_outlined_text(surf, font, f"{int(math.ceil(hero.hp))} / {int(hero.max_hp)}", WHITE, DARK_SLATE, rect.center, thickness=1)


def draw_team_ui(surf, team, side, dt):
    info = team.info
    card = card_rect(side)
    _panel(surf, card, info["bar_colors"][0])
    pad = 12

    # Title (auto-shrinks to fit)
    font = fit_font(info["name"], card.width - pad * 2, 22, 9)
    x = card.x + (card.width - font.size(info["name"])[0]) // 2
    for text, col in info["title_parts"]:
        t = font.render(text, True, col)
        o = font.render(text, True, INK)
        surf.blit(o, (x + 1, card.y + 14 + 1))
        surf.blit(t, (x, card.y + 14))
        x += t.get_width()

    fighters = [f for f in team.fighters if f.hud]
    if len(fighters) == 1:
        hero = fighters[0]
        pr = 25
        pc = (card.x + pad + pr, card.y + 78)
        draw_ball_avatar(surf, hero.type, pc[0], pc[1], pr)
        if not hero.alive:
            _ko(surf, pc, pr)
        bar = pygame.Rect(pc[0] + pr + 8, pc[1] - 15, card.right - pad - (pc[0] + pr + 8), 30)
        _hp_bar(surf, bar, hero, dt, get_font(17))
    else:
        top = card.y + 44                      # just under the title
        avail = (card.bottom - 42) - top       # stop above the ATTACK bar
        row_h = min(34, avail // len(fighters))
        for i, hero in enumerate(fighters):
            pr = max(9, row_h // 2 - 2)
            cy = top + i * row_h + row_h // 2
            pc = (card.x + pad + pr, cy)
            draw_ball_avatar(surf, hero.type, pc[0], pc[1], pr)
            if not hero.alive:
                _ko(surf, pc, pr)
            bx = pc[0] + pr + 8
            bh = min(20, row_h - 3)
            bar = pygame.Rect(bx, cy - bh // 2, card.right - pad - bx, bh)
            _hp_bar(surf, bar, hero, dt, get_font(12 if bh >= 18 else 10))

    # Attack cooldown
    lbl = get_font(11).render("ATTACK", True, (160, 150, 170))
    surf.blit(lbl, (card.x + pad, card.bottom - 39))
    cd = pygame.Rect(card.x + pad + lbl.get_width() + 6, card.bottom - 37, card.width - pad * 2 - lbl.get_width() - 6, 9)
    pygame.draw.rect(surf, (238, 232, 240), cd, border_radius=5)
    fw = int(cd.width * team.cooldown_ratio)
    if fw > 0:
        draw_gradient_bar(surf, pygame.Rect(cd.x, cd.y, fw, cd.height), *info["bar_colors"])
    if team.cooldown_ratio >= 0.98:
        pygame.draw.rect(surf, WHITE, cd, 2, border_radius=5)

    # SUPER bar(s): one per team on this side
    subs = getattr(team, "subs", [team])
    lbl = get_font(11).render("SUPER", True, (236, 150, 60))
    surf.blit(lbl, (card.x + pad, card.bottom - 22))
    x0 = cd.x
    w = (card.right - pad - x0 - 4 * (len(subs) - 1)) / len(subs)
    tick = pygame.time.get_ticks()
    for i, st in enumerate(subs):
        r = pygame.Rect(int(x0 + i * (w + 4)), card.bottom - 21, int(w), 12)
        _super_bar(surf, r, st, tick)
    if len(subs) == 2 and combo_for(subs[0].info["key"], subs[1].info["key"]):      # a pair with a team combo
        m = [t.meter for t in subs]
        hot = max(m) >= 70 and min(m) >= PARTNER_NEEDS
        star_poly(surf, int(x0 + w + 2), card.bottom - 15, 11 if hot and tick // 160 % 2 else 9, (255, 214, 84) if hot else (206, 196, 214), 0, INK)


def _super_bar(surf, r, st, tick):
    st.bar_rect = r              # stolen coins fly from / to here
    pygame.draw.rect(surf, (70, 56, 84), r, border_radius=r.height // 2)
    k = st.meter / 100.0
    full = r.width - 4
    fw = int(full * k)
    lost, when = getattr(st, "lost", (0.0, -9999))
    age = tick - when
    if lost and age < 600:       # the stolen chunk stays red for a moment
        lw = int(full * min(1.0 - k, lost / 100.0) * (1 - max(0, age - 250) / 350))
        pygame.draw.rect(surf, (250, 92, 92), (r.x + 2 + max(0, fw - 3), r.y + 2, lw + 3, r.height - 4), border_radius=3)
    if fw > 2:
        col = RAINBOW[(tick // 90) % 6] if k >= 0.999 else ((255, 206, 84) if k < 0.7 else (255, 158, 70))
        pygame.draw.rect(surf, col, (r.x + 2, r.y + 2, fw, r.height - 4), border_radius=4)
        pygame.draw.rect(surf, (255, 244, 206), (r.x + 4, r.y + 3, max(0, fw - 4), 2))
    if k >= 0.7:
        pygame.draw.rect(surf, (255, 236, 170), r, 1, border_radius=r.height // 2)


# ---------------------------------------------------------------- free-for-all HUD
def ffa_card(i, n):
    cols = 2 if n == 4 else 3
    w = (ARENA_RECT.width - 6 * (cols - 1)) // cols
    r, c = divmod(i, cols)
    x0 = ARENA_RECT.left
    if n == 5 and r == 1:
        x0 += (w + 6) // 2
    return pygame.Rect(x0 + c * (w + 6), 36 + r * 80, w, 74)


FFA_PILL = pygame.Rect(WIDTH // 2 - 58, 5, 116, 26)


def draw_ffa_ui(surf, sides, match_time, speed, dt):
    tick = pygame.time.get_ticks()
    for i, team in enumerate(sides):
        card = ffa_card(i, len(sides))
        _panel(surf, card, team.info["bar_colors"][0])
        core = [f for f in team.fighters if f.core]
        out = not any(f.alive for f in core)
        many = len(core) > 1
        face = next((f for f in core if f.alive), core[0])
        c = (card.x + 27, card.y + 38)
        draw_ball_avatar(surf, face.type, c[0], c[1], 20)
        x, w = card.x + 54, card.width - 62
        name = team.info["name"]
        t = fit_font(name, w, 14, 8).render(name, True, INK)
        surf.blit(t, (x, card.y + 17 - t.get_height() // 2 + 2))
        if many:       # squads: one little bar each
            sw = (w - 3 * (len(core) - 1)) / len(core)
            for j, f in enumerate(core):
                _hp_bar(surf, pygame.Rect(int(x + j * (sw + 3)), card.y + 30, int(sw), 16), f, dt, None)
        else:
            _hp_bar(surf, pygame.Rect(x, card.y + 30, w, 16), core[0], dt, get_font(10))
        _super_bar(surf, pygame.Rect(x, card.y + 52, w, 11), team, tick)
        if out:
            veil = pygame.Surface(card.size, pygame.SRCALPHA)
            pygame.draw.rect(veil, (60, 48, 76, 170), veil.get_rect(), border_radius=16)
            surf.blit(veil, card)
            draw_outlined_text(surf, get_font(24), "K.O.", (255, 130, 130), INK, card.center, 2)
    mins, secs = int(match_time) // 60, int(match_time) % 60
    pygame.draw.rect(surf, (255, 206, 90) if speed > 1 else (244, 238, 248), FFA_PILL, border_radius=13)
    pygame.draw.rect(surf, INK, FFA_PILL, 2, border_radius=13)
    t = get_font(14).render(f"{mins:02d}:{secs:02d}   x{speed}", True, INK)
    surf.blit(t, t.get_rect(center=FFA_PILL.center))


def draw_ffa_winner(surf, order, anim):
    """Free-for-all results: everyone ranked, last one standing on top."""
    anim -= 1.15
    if anim <= 0:
        return
    shade = pygame.Surface(ARENA_RECT.size)
    shade.fill((30, 22, 52))
    shade.set_alpha(min(175, int(anim * 400)))
    surf.blit(shade, ARENA_RECT)
    clip = surf.get_clip()
    surf.set_clip(ARENA_RECT)
    head = f"{order[0].info['name']} WINS!"
    draw_outlined_text(surf, fit_font(head, ARENA_RECT.width - 40, 38, 16), head, DEKATSUYO_GOLD, INK, (ARENA_RECT.centerx, ARENA_RECT.top + 42), 4)
    y = ARENA_RECT.top + 84
    left = ARENA_RECT.bottom - 14 - y
    h1 = 128
    h = min(98, (left - h1) // max(1, len(order) - 1) - 8)
    for i, team in enumerate(order):
        k = min(1.0, max(0.0, (anim - i * 0.09) / 0.25))
        hh = h1 if i == 0 else h
        box = pygame.Rect(ARENA_RECT.left + 12 + int((1 - k) ** 3 * 560), y, ARENA_RECT.width - 24, hh)
        y += hh + 8
        col = team.info["bar_colors"][0]
        pygame.draw.rect(surf, _light(col, 0.35 if i == 0 else 0.8), box, border_radius=18)
        pygame.draw.rect(surf, DEKATSUYO_GOLD if i == 0 else _dark(col, 0.85), box, 5 if i == 0 else 2, border_radius=18)
        place = ("1ST", "2ND", "3RD", "4TH", "5TH", "6TH")[i]
        draw_outlined_text(surf, get_font(26 if i == 0 else 19), place, DEKATSUYO_GOLD if i == 0 else WHITE, INK, (box.x + 38, box.centery), 2)
        f = _faces(team)
        r = 38 if i == 0 else min(28, hh // 2 - 7)
        hop = int(abs(math.sin(anim * 5)) * 8) if i == 0 else 0
        for j, q in enumerate(f):
            draw_ball_avatar(surf, q.type, box.x + 116 + int((j - (len(f) - 1) / 2) * r * 1.2), box.centery - hop, r if len(f) == 1 else int(r * 0.8))
        name = team.info["name"]
        t = fit_font(name, 270, 24 if i == 0 else 18, 10).render(name, True, INK)
        surf.blit(t, t.get_rect(midleft=(box.x + 172, box.centery - hh * 0.2)))
        s = team.stats
        txt = f"{s['dealt']:.0f} damage   {s['kos']} KO{'' if s['kos'] == 1 else 's'}   {s['supers']} super{'' if s['supers'] == 1 else 's'}"
        t = fit_font(txt, 280, 16, 10).render(txt, True, _dark(col, 0.5))
        surf.blit(t, t.get_rect(midleft=(box.x + 172, box.centery + hh * 0.2)))
    surf.set_clip(clip)


def _ko(surf, center, r):
    s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
    pygame.draw.circle(s, (40, 30, 50, 150), (r + 2, r + 2), r + 1)
    surf.blit(s, s.get_rect(center=center))
    draw_outlined_text(surf, get_font(max(10, r // 2 + 6)), "KO", (255, 120, 120), WHITE, center, 1)


VS_RECT = pygame.Rect(WIDTH // 2 - 34, CARD_TOP + 34, 68, 112)


def draw_vs_badge(surf, match_time, speed=1):
    c = (WIDTH // 2, CARD_TOP + 56)
    pygame.draw.circle(surf, DARK_SLATE, (c[0], c[1] + 4), 22)
    pygame.draw.circle(surf, DARK_SLATE, c, 21)
    pygame.draw.circle(surf, DEKATSUYO_GOLD, c, 21, 3)
    draw_outlined_text(surf, get_font(17), "VS", WHITE, DARK_SLATE, c, 1)
    mins, secs = int(match_time) // 60, int(match_time) % 60
    draw_outlined_text(surf, get_font(14), f"{mins:02d}:{secs:02d}", WHITE, INK, (c[0], c[1] + 34), 2)
    pill = pygame.Rect(0, 0, 44, 22)
    pill.center = (c[0], c[1] + 62)
    pygame.draw.rect(surf, (255, 206, 90) if speed > 1 else (244, 238, 248), pill, border_radius=11)
    pygame.draw.rect(surf, INK, pill, 2, border_radius=11)
    t = get_font(13).render(f"x{speed}", True, INK)
    surf.blit(t, t.get_rect(center=pill.center))


def _light(col, k):
    return tuple(int(v + (255 - v) * k) for v in col[:3])


def _dark(col, k=0.62):
    return tuple(int(v * k) for v in col[:3])


def _faces(team):
    """Who represents a team on the results card: squads send one random member, everyone else their main(s)."""
    main = [f for f in team.fighters if f.core]
    if len(main) <= 2:
        return main
    if getattr(team, "face", None) is None:
        team.face = random.choice(main)
    return [team.face]


def draw_winner(surf, left, right, side, anim, label="WINS!"):
    """Results: each team keeps ITS side of the screen, in its own colour, with its own numbers under its own face."""
    anim -= 1.15   # let the K.O. moment play first
    if anim <= 0:
        return
    shade = pygame.Surface(ARENA_RECT.size)
    shade.fill((30, 22, 52))
    shade.set_alpha(min(165, int(anim * 400)))
    surf.blit(shade, ARENA_RECT)
    win = left if side == "LEFT" else right
    k = min(1.0, anim / 0.25)
    slide = int((1 - (1 - (1 - k) ** 3)) * 330)

    # headline
    head = f"{win.info['name']} {label}"
    draw_outlined_text(surf, fit_font(head, ARENA_RECT.width - 40, 38, 16), head, DEKATSUYO_GOLD, INK,
                       (ARENA_RECT.centerx, ARENA_RECT.top + 40 - slide // 3), 4)

    top, h, gap = ARENA_RECT.top + 88, 546, 10
    w = (ARENA_RECT.width - 20 - gap) // 2
    rows = [("DAMAGE", "dealt", sum), ("BIGGEST HIT", "best", max), ("BEST COMBO", "maxcombo", max), ("SUPERS", "supers", sum)]

    def val(t, key, fn):
        return int(round(fn([s.stats[key] for s in getattr(t, "subs", [t])])))

    clip = surf.get_clip()
    surf.set_clip(ARENA_RECT)
    for team, sd, x in ((left, "LEFT", ARENA_RECT.left + 10 - slide), (right, "RIGHT", ARENA_RECT.left + 10 + w + gap + slide)):
        won, other = team is win, right if team is left else left
        col = team.info["bar_colors"][0]
        box = pygame.Rect(x, top, w, h)
        pygame.draw.rect(surf, (52, 38, 70), box.move(0, 6), border_radius=22)
        pygame.draw.rect(surf, _light(col, 0.82), box, border_radius=22)
        hd = pygame.Rect(x, top, w, 170)
        pygame.draw.rect(surf, _light(col, 0.12 if won else 0.42), hd, border_top_left_radius=22, border_top_right_radius=22)
        if won:   # sun-rays behind the winner
            surf.set_clip(hd.inflate(-14, -8).clip(ARENA_RECT))
            for i in range(10):
                a = anim * 0.6 + i * math.tau / 10
                pygame.draw.polygon(surf, _light(col, 0.4), [(box.centerx, top + 90), (box.centerx + math.cos(a) * 200, top + 90 + math.sin(a) * 200),
                                                              (box.centerx + math.cos(a + 0.3) * 200, top + 90 + math.sin(a + 0.3) * 200)])
            surf.set_clip(ARENA_RECT)
        # WINNER / DEFEATED tag
        tag = pygame.Rect(0, 0, 126, 26)
        tag.center = (box.centerx, top + 22)
        pygame.draw.rect(surf, DEKATSUYO_GOLD if won else (150, 140, 162), tag, border_radius=13)
        pygame.draw.rect(surf, INK, tag, 2, border_radius=13)
        t = get_font(15).render("WINNER" if won else "DEFEATED", True, INK if won else WHITE)
        surf.blit(t, t.get_rect(center=tag.center))
        # faces
        shown = [f for st in getattr(team, "subs", [team]) for f in _faces(st)][:4]
        n = len(shown)
        r = {1: 40, 2: 33, 3: 25}.get(n, 21)
        step = min(r * 2 + 6, (w - 24 - r * 2) // max(1, n - 1))
        for i, f in enumerate(shown):
            fx = box.centerx + int((i - (n - 1) / 2) * step)
            fy = top + 92 - (int(abs(math.sin(anim * 5 + i * 0.7)) * 10) if won else 0)
            draw_ball_avatar(surf, f.type, fx, fy, r)
        name = team.info["name"]
        draw_outlined_text(surf, fit_font(name, w - 24, 22, 9), name, WHITE, INK, (box.centerx, top + 151), 2)
        # this team's numbers (the better one of the two gets a gold plate)
        for i, (lab, key, fn) in enumerate(rows):
            if anim < 0.3 + i * 0.12:
                break
            a, b = val(team, key, fn), val(other, key, fn)
            row = pygame.Rect(x + 12, top + 186 + i * 74, w - 24, 64)
            pygame.draw.rect(surf, (255, 240, 184) if a > b else (255, 255, 255), row, border_radius=12)
            pygame.draw.rect(surf, DEKATSUYO_GOLD if a > b else _light(col, 0.5), row, 2, border_radius=12)
            t = get_font(12).render(lab, True, (112, 98, 126))
            surf.blit(t, t.get_rect(center=(row.centerx, row.y + 16)))
            t = get_font(30).render(str(a), True, _dark(col))
            surf.blit(t, t.get_rect(center=(row.centerx, row.y + 42)))
        if anim > 0.9:
            best = max([f for f in team.fighters if f.core], key=lambda f: getattr(f, "dealt", 0))
            squad = [f for f in team.fighters if f.core]
            if n > 1:
                txt = f"top hitter: {name_of(best)}"
            elif not won:
                txt = "knocked out"
            elif len(squad) > 2:
                txt = f"{sum(f.alive for f in squad)} of {len(squad)} still standing"
            else:
                txt = f"{max(0, math.ceil(best.hp))} HP left"
            t = fit_font(txt, w - 24, 15, 9).render(txt, True, _dark(col))
            surf.blit(t, t.get_rect(center=(box.centerx, box.bottom - 24)))
        pygame.draw.rect(surf, DEKATSUYO_GOLD if won else _dark(col, 0.8), box, 6 if won else 3, border_radius=22)
    surf.set_clip(clip)


# Tap targets under the arena (also used for mouse clicks)
_BY = ARENA_RECT.bottom + 14
_BW = (ARENA_RECT.width - 32) // 3
BUTTONS = {
    "MENU": pygame.Rect(ARENA_RECT.left, _BY, _BW, 52),
    "REMATCH": pygame.Rect(ARENA_RECT.left + _BW + 16, _BY, _BW, 52),
    "RANDOM": pygame.Rect(ARENA_RECT.right - _BW, _BY, _BW, 52),
}
_BTN_STYLE = {
    "MENU": ("MENU", "pick fighters", (255, 160, 185)),
    "REMATCH": ("REMATCH", "go again", (250, 205, 90)),
    "RANDOM": ("RANDOM", "new matchup", (140, 180, 235)),
}


def _arrow(surf, cx, cy, flip, col):
    d = -1 if flip else 1
    pygame.draw.polygon(surf, col, [(cx - 5 * d, cy - 7), (cx + 6 * d, cy), (cx - 5 * d, cy + 7)])


def draw_footer(surf, pressed=None, labels=None):
    pressed = pressed or {}
    for name, rect in BUTTONS.items():
        big, small, col = (labels or {}).get(name) or _BTN_STYLE[name]
        down = name in pressed
        r = rect.move(0, 4 if down else 0)
        if not down:
            pygame.draw.rect(surf, (90, 76, 104), rect.move(0, 5), border_radius=16)
        pygame.draw.rect(surf, col, r, border_radius=16)
        pygame.draw.rect(surf, (255, 255, 255), (r.x + 6, r.y + 4, r.width - 12, 10), border_radius=6)
        pygame.draw.rect(surf, INK, r, 3, border_radius=16)
        draw_outlined_text(surf, get_font(19), big, WHITE, INK, (r.centerx, r.centery - 6), 2)
        t = get_font(11).render(small, True, INK)
        surf.blit(t, t.get_rect(center=(r.centerx, r.centery + 15)))

