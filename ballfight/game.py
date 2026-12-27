"""Main loop: input, simulation step, rendering. Async so it also runs in the browser (pygbag)."""
import asyncio
import random

import pygame

from .config import WIDTH, HEIGHT, FPS, WHITE, ARENA_RECT
from .assets import init_assets
from .audio import SETTINGS, SFX_WARN, SFX_CHARGE, SFX_CHEER, SFX_CLICK, play_music, toggle_mute
from .cup import Cup
from .juice import init_fx, BigText, Confetti
from . import store
from .store import SET
from .stages import STAGES, THEMED, Weather, load_stage, stage_objects
from .supers import draw_cutin, step_cutin
from .fonts import get_font
from .drawing import draw_outlined_text
from .voices import init_voices
from .teams import build_ffa, build_side, sub_teams
from .menu import SelectMenu
from . import fighters  # noqa: F401  (registers all characters)
from .sim import new_world, step_battle, step_fx, draw_battle
from .ui import (BUTTONS, FFA_PILL, VS_RECT, card_rect, draw_ffa_ui, draw_ffa_winner, draw_footer, draw_team_ui,
                 draw_vs_badge, draw_winner)


READY_TIME, GO_TIME = 1.1, 0.7  # "READY?" freezes the fight, "GO!" shows as it starts


def draw_ready_go(surf, timer):
    """timer counts down from READY_TIME + GO_TIME."""
    if timer > GO_TIME:
        t = (READY_TIME + GO_TIME - timer) / READY_TIME      # 0 -> 1 during READY?
        text, col, size = "READY?", (255, 150, 180), 64
    else:
        t = 1 - timer / GO_TIME                               # 0 -> 1 during GO!
        text, col, size = "GO!", (250, 205, 90), 92
    pop = min(1.0, t / 0.18)
    scale = 1.6 - 0.6 * (1 - (1 - pop) ** 3)                  # slams in from big to normal
    cx, cy = ARENA_RECT.center
    # angled band behind the text
    band_h = int(110 * min(1.0, t / 0.12))
    if band_h > 2:
        band = pygame.Surface((WIDTH, band_h), pygame.SRCALPHA)
        band.fill((40, 32, 52, 170))
        band = pygame.transform.rotate(band, 6)
        surf.blit(band, band.get_rect(center=(cx, cy)))
    font = get_font(int(size * scale))
    alpha_out = timer < 0.15 and text == "GO!"
    if not alpha_out:
        draw_outlined_text(surf, font, text, col, (40, 32, 52), (cx, cy), 4)



class Match:
    """Everything belonging to one fight. sides = lists of roster keys: two lists, or 4-6 single ones for FFA."""
    def __init__(self, sides, stage, mode="1v1", events=True):
        self.mode = mode
        if mode == "FFA":
            self.sides = build_ffa([s[0] for s in sides])
        else:
            self.sides = [build_side(sides[0], "LEFT"), build_side(sides[1], "RIGHT", boss=mode == "RAID")]
        self.stage = stage
        self.bg, self.arena, self.arena_pos = load_stage(stage)
        self.world = new_world(stage=stage_objects(stage), events=events)
        self.world["mode"] = mode
        self.world["charge"] = 0.6 if mode == "FFA" else 1.0     # more fighters = more hits, so bars fill slower each
        self.weather = Weather(stage)
        self.winner = None
        self.out = []            # sides in the order they were knocked out
        self.anim = 0.0
        self.ready = READY_TIME + GO_TIME
        self.cheered = False
        play_music("boss" if mode == "RAID" else "battle")

    @property
    def fighters(self):
        return [f for s in self.sides for f in s.fighters]

    @property
    def order(self):
        """Best to worst (free-for-all results)."""
        return [self.winner] + [s for s in reversed(self.out) if s is not self.winner]

    def record(self):
        won = [t.info["key"] for t in sub_teams(self.winner)]
        store.record(self.mode, won, [t.info["key"] for s in self.sides for t in sub_teams(s)])

    def step(self, dt):
        """Advance the battle by dt seconds of real time."""
        w = self.world
        cam = w["cam"]
        if self.ready > 0:
            was = self.ready > GO_TIME
            self.ready = max(0.0, self.ready - dt)
            if was and self.ready <= GO_TIME:
                SFX_CHARGE.play()
        bdt = cam.tick(dt)
        if w["cutin"]:
            me = w["cutin"]["s"].owner.side_key
            step_cutin(w, dt, [f for f in self.fighters if f.side_key != me])
            return
        if self.winner is None and self.ready <= GO_TIME and bdt > 0:
            step_battle(self.sides, w, bdt)
            fallen = [s for s in self.sides if s not in self.out and not any(f.alive and f.core for f in s.fighters)]
            fallen.sort(key=lambda s: sum(t.stats["dealt"] for t in sub_teams(s)))    # same-moment KO: more damage ranks higher
            for s in fallen:
                self.out.append(s)
                for f in s.fighters:
                    f.hp = 0.0                   # helpers leave with their boss
            left = [s for s in self.sides if s not in self.out]
            if len(left) <= 1:
                self.winner = left[0] if left else self.out[-1]
                cam.hitstop(0.25)
                cam.slowmo(1.0, 0.25)
                w["effects_top"].append(BigText("K.O.!!", (255, 96, 104), ARENA_RECT.centery, 104, 1.25))
                play_music("victory", loop=False)
        elif self.winner:
            self.anim += dt
            if self.anim > 1.15 and not self.cheered:
                self.cheered = True
                SFX_CHEER.play()
                w["confetti"] = [Confetti() for _ in range(70)] + [Confetti(x, 520, True) for x in (60, 480) for _ in range(28)]
        step_fx(self.fighters, w, bdt)

    def tick_deco(self, dt):
        self.weather.update(dt, self.world.get("wind", 0.0))
        for c in self.world.get("confetti", ()):
            c.update(dt)
            if c.life <= 0 and self.anim < 7:
                c.__init__()

    def draw(self, frame, dt, speed, pressed, label="WINS!", labels=None):
        w = self.world
        frame.blit(self.bg, (0, 0))
        if self.mode == "FFA":
            draw_ffa_ui(frame, self.sides, w["time"], speed, dt)
        else:
            draw_team_ui(frame, self.sides[0], "LEFT", dt)
            draw_team_ui(frame, self.sides[1], "RIGHT", dt)
            draw_vs_badge(frame, w["time"], speed)
        draw_battle(frame, self.sides, w, w["time"], self.arena, self.arena_pos)
        self.weather.draw(frame)
        if self.ready > 0:
            draw_ready_go(frame, self.ready)
        for c in w.get("confetti", ()):
            c.draw(frame)
        if self.winner:
            if self.mode == "FFA":
                draw_ffa_winner(frame, self.order, self.anim)
            else:
                draw_winner(frame, *self.sides, "LEFT" if self.winner is self.sides[0] else "RIGHT", self.anim, label)
        draw_footer(frame, pressed, labels)
        if w["cutin"]:
            draw_cutin(frame, w)

    def present(self, screen, frame):
        k = self.world["shake"] if SET["shake"] else 0.0
        ox = int(random.uniform(-k, k)) if k > 0.5 else 0
        oy = int(random.uniform(-k, k)) if k > 0.5 else 0
        self.world["cam"].present(screen, frame, ox, oy)


async def main():
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Chiikawa Ball Fight")
    clock = pygame.time.Clock()
    init_assets()
    init_voices()
    init_fx()
    frame = pygame.Surface((WIDTH, HEIGHT))
    store.load()
    SETTINGS["mute"] = not SET["sound"]
    menu = SelectMenu()
    screen_mode = "MENU"  # MENU, BRACKET (cup) or FIGHT
    cup = match = None
    menu_stage = random.choice(THEMED)
    menu_weather = Weather(menu_stage)
    speed, pressed = 1, {}
    play_music("menu")

    def pick_stage():
        return random.choice(THEMED) if SET["stage"] == "RANDOM" else SET["stage"] if SET["stage"] in STAGES else "CLASSIC"

    def new_match():
        if cup:
            a, b = cup.match()
            final = cup.round == 2
            m = Match([[a], [b]], pick_stage(), "CUP", SET["events"])
            if final:
                play_music("boss")
            return m
        sides = [[k] for k in menu.picks("FFA")] if menu.kind == "FFA" else [menu.picks("LEFT"), menu.picks("RIGHT")]
        return Match(sides, pick_stage(), menu.kind, SET["events"])

    while True:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        action = click = None
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if screen_mode == "MENU" and menu.page != "MAIN":
                        menu.pages.back()
                        continue
                    pygame.quit()
                    return
                if event.key == pygame.K_n:
                    toggle_mute()
                elif screen_mode == "BRACKET":
                    action = "BRACKET_GO"
                elif screen_mode == "MENU":
                    if menu.page != "MAIN":
                        pass
                    elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                        action = "FIGHT"
                    elif event.key in (pygame.K_1, pygame.K_2):
                        menu.cycle("LEFT" if event.key == pygame.K_1 else "RIGHT")
                else:
                    action = {pygame.K_m: "MENU", pygame.K_r: "REMATCH", pygame.K_SPACE: "REMATCH", pygame.K_f: "SPEED"}.get(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                click = event.pos   # touch screens send taps as left clicks

        # ---------------- SCREENS ----------------
        if screen_mode in ("MENU", "BRACKET"):
            play_music("menu")
            menu_weather.update(dt)
            frame.blit(load_stage(menu_stage)[0], (0, 0))
            menu_weather.draw(frame)
            if screen_mode == "MENU":
                if click and menu.click(click) == "FIGHT":
                    action = "FIGHT"
                menu.draw(frame, dt)
                if action == "FIGHT":
                    if menu.kind == "CUP":
                        cup, screen_mode = Cup(menu.picks("LEFT")[0]), "BRACKET"
                    else:
                        match, screen_mode = new_match(), "FIGHT"
                        SFX_WARN.play()
            else:
                cup.draw(frame, dt)
                if click or action == "BRACKET_GO":
                    SFX_CLICK.play()
                    if cup.over:
                        cup, screen_mode = None, "MENU"
                    else:
                        match, screen_mode = new_match(), "FIGHT"
                        SFX_WARN.play()
            screen.blit(frame, (0, 0))
        else:
            if click:
                action = next((n for n, r in BUTTONS.items() if r.collidepoint(click)), None)
                ffa = match.mode == "FFA"
                if (FFA_PILL.inflate(40, 30) if ffa else VS_RECT).collidepoint(click):
                    action = "SPEED"
                elif not ffa and (card_rect("LEFT").collidepoint(click) or card_rect("RIGHT").collidepoint(click)):
                    action = "MENU"
                elif ARENA_RECT.collidepoint(click):
                    if match.winner:
                        if match.anim > 1.8:
                            action = "RANDOM" if cup else "REMATCH"
            if action:
                pressed[action] = 0.15
                SFX_CLICK.play()
                if action == "MENU":
                    screen_mode, cup = "MENU", None
                elif action == "SPEED":
                    speed = speed % 3 + 1
                elif action == "REMATCH" and not (cup and match.winner):
                    match = new_match()
                elif cup and match.winner:
                    screen_mode = "BRACKET"
                elif action == "RANDOM" and not cup:
                    menu.randomize()
                    match = new_match()
            for k in list(pressed):
                pressed[k] -= dt
                if pressed[k] <= 0:
                    del pressed[k]
            had = match.winner
            for _ in range(1 if match.winner or match.world["cutin"] else speed):
                match.step(dt)
            if match.winner and not had:
                match.record()
                if cup:
                    cup.report(match.winner.info["key"])
            match.tick_deco(dt)
            labels = {"RANDOM": ("NEXT", "to the bracket", (140, 180, 235))} if cup else None
            match.draw(frame, dt, speed, pressed, "WINS THE CUP!" if cup and cup.over else "WINS!", labels)
            match.present(screen, frame)
        pygame.display.flip()
        await asyncio.sleep(0)  # lets the browser breathe (required for the web build)
