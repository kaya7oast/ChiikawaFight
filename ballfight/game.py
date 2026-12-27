"""Main loop: input, simulation step, rendering. Async so it also runs in the browser (pygbag)."""
import asyncio
import random

import pygame

from .config import WIDTH, HEIGHT, FPS, WHITE, ARENA_RECT
from .assets import init_assets
from .audio import SFX_WARN, SFX_CHARGE, SFX_CHEER, SFX_CLICK, play_music, toggle_mute
from . import profile
from .cup import Cup
from .events import throw_snack
from .juice import init_fx, BigText, Confetti, say
from .stages import STAGES, Weather, load_stage, stage_objects
from .supers import draw_cutin, step_cutin
from .fonts import get_font
from .drawing import draw_outlined_text
from .voices import init_voices
from .teams import build_side
from .menu import SelectMenu
from .demo import IntroDemo
from . import fighters  # noqa: F401  (registers all characters)
from .sim import new_world, step_battle, step_fx, draw_battle
from .ui import draw_team_ui, draw_vs_badge, draw_winner, draw_footer, BUTTONS, VS_RECT, card_rect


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


SNACK_COOLDOWN = 5.0


class Match:
    """Everything belonging to one fight."""
    def __init__(self, left, right, stage, boss=False, title=None):
        self.left, self.right = build_side(left, "LEFT"), build_side(right, "RIGHT", boss=boss)
        self.stage = stage
        self.bg, self.arena, self.arena_pos = load_stage(stage)
        self.world = new_world(stage=stage_objects(stage))
        self.weather = Weather(stage)
        self.boss = boss
        self.winner = self.loser = self.side = None
        self.anim, self.coins = 0.0, None
        self.ready = READY_TIME + GO_TIME
        self.snack_cd = 0.0
        self.cheered = False
        say(self.world, title or f"{self.left.info['name']} vs {self.right.info['name']}!")
        say(self.world, f"{stage.title()} stage: watch out for {STAGES[stage]['note']}!", (190, 226, 255))
        play_music("boss" if boss else "battle")

    @property
    def fighters(self):
        return self.left.fighters + self.right.fighters

    def step(self, dt):
        """Advance the battle by dt seconds of real time."""
        w = self.world
        cam = w["cam"]
        self.snack_cd = max(0.0, self.snack_cd - dt)
        if self.ready > 0:
            was = self.ready > GO_TIME
            self.ready = max(0.0, self.ready - dt)
            if was and self.ready <= GO_TIME:
                SFX_CHARGE.play()
        bdt = cam.tick(dt)
        if w["cutin"]:
            foes = self.right.fighters if w["cutin"]["s"].owner in self.left.fighters else self.left.fighters
            step_cutin(w, dt, foes)
            return
        if self.winner is None and self.ready <= GO_TIME and bdt > 0:
            was_ot = w.get("overtime")
            step_battle(self.left, self.right, w, bdt)
            if w.get("overtime") and not was_ot:
                play_music("boss")
            lose_r = not any(f.alive and f.core for f in self.right.fighters)
            lose_l = not any(f.alive and f.core for f in self.left.fighters)
            if lose_r or lose_l:
                self.winner, self.loser, self.side = (self.left, self.right, "LEFT") if lose_r else (self.right, self.left, "RIGHT")
                cam.hitstop(0.25)
                cam.slowmo(1.0, 0.25)
                w["effects_top"].append(BigText("K.O.!!", (255, 96, 104), ARENA_RECT.centery, 104, 1.25))
                say(w, f"{self.winner.info['name']} WINS!!", (255, 220, 110))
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

    def draw(self, frame, dt, speed, pressed, label="WINS!", hint=None, labels=None):
        w = self.world
        frame.blit(self.bg, (0, 0))
        draw_team_ui(frame, self.left, "LEFT", dt)
        draw_team_ui(frame, self.right, "RIGHT", dt)
        draw_vs_badge(frame, w["time"], speed, bool(w.get("overtime")))
        draw_battle(frame, self.left, self.right, w, w["time"], self.arena, self.arena_pos)
        self.weather.draw(frame)
        if self.ready > 0:
            draw_ready_go(frame, self.ready)
        if self.winner:
            draw_winner(frame, self.winner, self.side, self.anim, self.loser, self.coins, label)
        for c in w.get("confetti", ()):
            c.draw(frame)
        if hint is None and not self.winner:
            hint = "tap the arena to throw a snack!" if self.snack_cd <= 0 else f"next snack in {self.snack_cd:.0f}s"
        draw_footer(frame, pressed, w["log"], hint, labels)
        if w["cutin"]:
            draw_cutin(frame, w)

    def present(self, screen, frame):
        k = self.world["shake"]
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
    save = profile.load()
    menu = SelectMenu()
    menu.save = save
    screen_mode = "MENU"  # MENU, INTRO (character demos), BRACKET (cup) or FIGHT
    intro = cup = match = None
    menu_stage = random.choice(list(STAGES))
    menu_weather = Weather(menu_stage)
    speed, pressed = 1, {}
    play_music("menu")

    def pick_stage():
        return random.choice(list(STAGES)) if menu.stage == "RANDOM" else menu.stage

    def new_match():
        if cup:
            a, b = cup.match()
            final = cup.round == 2
            m = Match([a], [b], pick_stage(), title="THE GRAND FINAL!" if final else None)
            if final:
                play_music("boss")
            return m
        return Match(menu.picks("LEFT"), menu.picks("RIGHT"), pick_stage(), boss=menu.kind == "RAID")

    def finish(m):
        """Called once when a match gets a winner."""
        if cup:
            key = m.winner.info["key"]
            cup.report(key)
            if cup.over:
                save["cups"] += 1
                if menu.cheer and key == cup.champion:
                    save["coins"] += 300
                    m.coins = (300, "your champion took the cup!")
                profile.save(save)
        else:
            if m.boss and m.side == "LEFT":
                save["raids"] += 1
            m.coins = profile.settle(save, menu.cheer, m.side)

    while True:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        action = click = None
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    return
                if event.key == pygame.K_n:
                    toggle_mute()
                elif screen_mode == "INTRO":
                    intro.click("SKIP_ALL" if event.key == pygame.K_s else "NEXT")
                elif screen_mode == "BRACKET":
                    action = "BRACKET_GO"
                elif screen_mode == "MENU":
                    if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                        action = "FIGHT"
                    elif event.key == pygame.K_d:
                        menu.intro_on = not menu.intro_on
                    elif event.key in (pygame.K_1, pygame.K_2):
                        menu.cycle("LEFT" if event.key == pygame.K_1 else "RIGHT")
                else:
                    action = {pygame.K_m: "MENU", pygame.K_r: "REMATCH", pygame.K_SPACE: "REMATCH", pygame.K_f: "SPEED"}.get(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                click = event.pos   # touch screens send taps as left clicks

        # ---------------- SCREENS ----------------
        if screen_mode == "INTRO":
            if click:
                intro.click(click)
            bg, arena, pos = load_stage(match.stage)
            frame.blit(bg, (0, 0))
            intro.update(dt)
            intro.draw(frame, arena, pos)
            screen.blit(frame, (0, 0))
            if intro.done:
                screen_mode = "FIGHT"
                SFX_WARN.play()
        elif screen_mode in ("MENU", "BRACKET"):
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
                        match = new_match()
                        if menu.intro_on:
                            intro, screen_mode = IntroDemo(menu.picks("LEFT"), menu.picks("RIGHT")), "INTRO"
                        else:
                            screen_mode = "FIGHT"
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
                if VS_RECT.collidepoint(click):
                    action = "SPEED"
                elif card_rect("LEFT").collidepoint(click) or card_rect("RIGHT").collidepoint(click):
                    action = "MENU"
                elif ARENA_RECT.collidepoint(click):
                    if match.winner:
                        if match.anim > 1.8:
                            action = "RANDOM" if cup else "REMATCH"
                    elif match.snack_cd <= 0 and match.ready <= 0:
                        throw_snack(match.world, *click)
                        match.snack_cd = SNACK_COOLDOWN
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
                finish(match)
            match.tick_deco(dt)
            labels = {"RANDOM": ("NEXT", "to the bracket", (140, 180, 235))} if cup else None
            match.draw(frame, dt, speed, pressed, "WINS THE CUP!" if cup and cup.over else "WINS!", None, labels)
            match.present(screen, frame)
        pygame.display.flip()
        await asyncio.sleep(0)  # lets the browser breathe (required for the web build)
