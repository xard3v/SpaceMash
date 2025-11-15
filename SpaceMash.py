#gpt game v1.2
# SpaceMash - Redesigned
# Requirements implemented:
# - Default fullscreen 1920x1080 (FHD)
# - Slower, League-like dash (burst then parabolic decay)
# - Settings layout fixed (no overlapping text/buttons)
# - Professional fonts (tries Roboto/Bahnschrift, falls back)
# - Health bar shows only current hearts
# - UI scales to resolution and updates when toggling fullscreen / changing resolution

import random
import pygame
import sys
from math import copysign

# --- Config ---
FPS = 60

# Gameplay speeds & timers (tweak these constants to adjust feel)
PLAYER_SPEED = 6
BULLET_SPEED = 12
ASTEROID_MIN_SPEED = 3
ASTEROID_MAX_SPEED = 8
ENEMYSHIP_SPEED = 4
LASER_SPEED = 4

# Dash tuned to be slower and feel like LoL: moderate speed, long-ish duration with quadratic decay
DASH_SPEED = 10         # peak dash speed (lower = slower)
DASH_DURATION = 700     # ms - how long dash lasts
DASH_COOLDOWN = 900     # ms - cooldown between dashes

SPAWN_RATE = 500
ENEMY_SPAWN_RATE = 1800
LASER_SPAWN_RATE = 2200
POWERUP_SPAWN_RATE = 12000
DIFFICULTY_TIMER = 10000

# Colors
WHITE = (255, 255, 255)
BLACK = (8, 10, 18)
PANEL = (18, 22, 35)
ACCENT = (50, 150, 240)
ACCENT2 = (80, 200, 120)
RED = (220, 50, 50)
GREEN = (50, 200, 50)
YELLOW = (240, 230, 80)
ORANGE = (255, 140, 0)
PURPLE = (180, 60, 220)

# Resolution options (windowed list)
RESOLUTION_OPTIONS = [(800, 600), (1000, 700), (1280, 720), (1366, 768), (1600, 900)]

# --- Init Pygame ---
pygame.init()
pygame.display.set_caption("SpaceMash")

# default: fullscreen 1920x1080
DEFAULT_FS_W, DEFAULT_FS_H = 1920, 1080
screen = pygame.display.set_mode((DEFAULT_FS_W, DEFAULT_FS_H), pygame.FULLSCREEN)
clock = pygame.time.Clock()

# Font loader with fallbacks
def load_font_preferred(preferred_names, size):
    for name in preferred_names:
        path = pygame.font.match_font(name)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.Font(None, size)

# Try professional fonts first; fallback to default
TITLE_FONT = load_font_preferred(['bahnschrift', 'roboto', 'segoeui', 'arial'], 84)
BIG_FONT   = load_font_preferred(['bahnschrift', 'roboto', 'segoeui', 'arial'], 56)
MED_FONT   = load_font_preferred(['roboto', 'segoeui', 'arial'], 32)
SMALL_FONT = load_font_preferred(['roboto', 'segoeui', 'arial'], 20)

# Helpers
def clamp(v, a, b):
    return max(a, min(b, v))

def draw_text(surface, text, font, color, x, y, center=False):
    txt = font.render(text, True, color)
    rect = txt.get_rect(center=(x, y)) if center else txt.get_rect(topleft=(x, y))
    surface.blit(txt, rect)
    return rect

class Button:
    def __init__(self, rect, text, font, bg=PANEL, fg=WHITE, hover=ACCENT, radius=10):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.font = font
        self.bg = bg
        self.fg = fg
        self.hover = hover
        self.radius = radius
        self._hovered = False

    def draw(self, surf):
        self._hovered = self.rect.collidepoint(pygame.mouse.get_pos())
        color = self.hover if self._hovered else self.bg
        # subtle shadow
        pygame.draw.rect(surf, (10, 10, 12), self.rect.move(4, 6), border_radius=self.radius)
        pygame.draw.rect(surf, color, self.rect, border_radius=self.radius)
        draw_text(surf, self.text, self.font, self.fg, self.rect.centerx, self.rect.centery, center=True)

    def clicked(self, event):
        return (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and
                hasattr(event, 'pos') and self.rect.collidepoint(event.pos))

# Sprites
class Explosion(pygame.sprite.Sprite):
    def __init__(self, center, color=YELLOW):
        super().__init__()
        self.frames = [self._create_frame(i, color) for i in range(1, 9)]
        self.frame = 0
        self.image = self.frames[0]
        self.rect = self.image.get_rect(center=center)
        self.last_update = pygame.time.get_ticks()
        self.frame_rate = 40

    @staticmethod
    def _create_frame(i, color):
        surf = pygame.Surface((i*12, i*12), pygame.SRCALPHA)
        pygame.draw.circle(surf, color, (i*6, i*6), i*6)
        return surf

    def update(self):
        now = pygame.time.get_ticks()
        if now - self.last_update > self.frame_rate:
            self.last_update = now
            self.frame += 1
            if self.frame < len(self.frames):
                center = self.rect.center
                self.image = self.frames[self.frame]
                self.rect = self.image.get_rect(center=center)
            else:
                self.kill()

class Player(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        self.base_image = self._create_player_image()
        self.image = self.base_image.copy()
        sw, sh = pygame.display.get_surface().get_size()
        self.rect = self.image.get_rect(center=(sw // 2, sh - 120))
        self.speed = PLAYER_SPEED
        self.health = 3
        self.shoot_cooldown = 220
        self.last_shot = 0
        self.flame_frame = 0
        self.flame_timer = pygame.time.get_ticks()
        self.dash_cooldown = DASH_COOLDOWN
        self.last_dash = -10000
        self.is_dashing = False
        self.dash_end_time = 0
        self.last_dx = 0
        self.last_dy = -1

    @staticmethod
    def _create_player_image():
        # Star Wars style X-wing inspired ship
        img = pygame.Surface((60, 64), pygame.SRCALPHA)
        # Body
        pygame.draw.rect(img, (200, 200, 200), (24, 10, 12, 44))  # central fuselage
        # Wings - X shape
        pygame.draw.polygon(img, (180,180,180), [(0, 20), (20, 26), (0, 32)])  # left upper wing
        pygame.draw.polygon(img, (180,180,180), [(60, 20), (40, 26), (60, 32)])  # right upper wing
        pygame.draw.polygon(img, (180,180,180), [(0, 42), (20, 36), (0, 30)])  # left lower wing
        pygame.draw.polygon(img, (180,180,180), [(60, 42), (40, 36), (60, 30)])  # right lower wing
        # Cockpit
        pygame.draw.ellipse(img, (100, 100, 255), (26, 16, 8, 12))
        # Engines
        pygame.draw.rect(img, (230, 100, 100), (12, 12, 8, 8))
        pygame.draw.rect(img, (230, 100, 100), (40, 12, 8, 8))
        # Shadow on bottom
        shadow = pygame.Surface((60, 8), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 120), shadow.get_rect())
        img.blit(shadow, (0, 56), special_flags=pygame.BLEND_PREMULTIPLIED)
        return img

    def update(self, keys=None):
        if keys is None:
            keys = pygame.key.get_pressed()

        sw, sh = pygame.display.get_surface().get_size()
        dx = dy = 0
        moving = False
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            dx -= self.speed; moving = True; self.last_dx = -1
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            dx += self.speed; moving = True; self.last_dx = 1
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            dy -= self.speed; moving = True; self.last_dy = -1
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            dy += self.speed; moving = True; self.last_dy = 1

        now = pygame.time.get_ticks()

        # finish dash if time passed
        if self.is_dashing and now >= self.dash_end_time:
            self.is_dashing = False

        if self.is_dashing:
            # frac decreases from 1 -> 0 as time moves from start -> end
            frac = max(0.0, (self.dash_end_time - now) / DASH_DURATION)
            # progress (0..1) indicates how far through dash we are
            progress = 1.0 - frac
            # quadratic decay: initial full speed, then smooth slow-down
            dash_power = DASH_SPEED * (1.0 - (progress ** 2))
            # keep minimal movement to avoid stalling instantly
            dash_power = max(1.0, dash_power)
            dx = int(self.last_dx * dash_power)
            dy = int(self.last_dy * dash_power)

        self.rect.x = clamp(self.rect.x + dx, 0, sw - self.rect.width)
        self.rect.y = clamp(self.rect.y + dy, 0, sh - self.rect.height)

        # flame / thrust visual
        self.image = self.base_image.copy()
        if moving or self.is_dashing:
            if now - self.flame_timer > 60:
                self.flame_frame = (self.flame_frame + 1) % 3
                self.flame_timer = now
            flame_colors = [ORANGE, YELLOW, RED]
            pygame.draw.polygon(self.image, flame_colors[self.flame_frame], [(28, 54), (22, 68), (34, 68)])
        else:
            pygame.draw.polygon(self.image, ORANGE, [(28, 54), (24, 62), (32, 62)])

        angle = 8 if dx < 0 else (-8 if dx > 0 else 0)
        c = self.rect.center
        self.image = pygame.transform.rotate(self.image, angle)
        self.rect = self.image.get_rect(center=c)

    def shoot(self):
        now = pygame.time.get_ticks()
        if now - self.last_shot >= self.shoot_cooldown:
            self.last_shot = now
            b = Bullet(self.rect.centerx, self.rect.top)
            game.all_sprites.add(b)
            game.bullets.add(b)

    def dash(self):
        now = pygame.time.get_ticks()
        if now - self.last_dash >= self.dash_cooldown:
            self.last_dash = now
            self.is_dashing = True
            self.dash_end_time = now + DASH_DURATION

class Bullet(pygame.sprite.Sprite):
    def __init__(self, x, y):
        super().__init__()
        self.image = pygame.Surface((6, 14), pygame.SRCALPHA)
        pygame.draw.rect(self.image, YELLOW, (0, 0, 6, 14), border_radius=3)
        pygame.draw.rect(self.image, (255, 220, 80), (1, 2, 4, 10), border_radius=2)
        self.rect = self.image.get_rect(center=(x, y))
        self.speed = BULLET_SPEED

    def update(self):
        self.rect.y -= self.speed
        if self.rect.bottom < 0:
            self.kill()

class Asteroid(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        size = random.randint(18, 64)
        self.original = self._create_asteroid(size)
        self.image = self.original
        sw, sh = pygame.display.get_surface().get_size()
        self.rect = self.image.get_rect(center=(random.randint(0, max(0, sw - 1)), -size))
        self.speedy = random.uniform(ASTEROID_MIN_SPEED, ASTEROID_MAX_SPEED)
        self.speedx = random.uniform(-2.5, 2.5)
        self.rot = random.uniform(-5, 5)
        self.angle = 0
        self.health = max(1, size // 18)

    @staticmethod
    def _create_asteroid(size):
        base = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(base, (120, 30, 30), (size//2, size//2), size//2)
        pygame.draw.circle(base, (150, 50, 50), (size//2 - size//8, size//2 - size//8), int(size*0.45))
        for _ in range(max(2, size//10)):
            pygame.draw.circle(base, (180, 40, 40), (random.randint(4, size-4), random.randint(4, size-4)), random.randint(1, max(2, size//8)))
        pygame.draw.circle(base, (200, 70, 70), (size//2, size//2), max(1, size//12), 1)
        return base

    def update(self):
        sw, sh = pygame.display.get_surface().get_size()
        self.rect.y += self.speedy
        self.rect.x += self.speedx
        self.angle = (self.angle + self.rot) % 360
        c = self.rect.center
        self.image = pygame.transform.rotate(self.original, self.angle)
        self.rect = self.image.get_rect(center=c)
        if self.rect.top > sh + 60 or self.rect.right < -60 or self.rect.left > sw + 60:
            self.kill()

class EnemyShip(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        self.image = pygame.Surface((44, 36), pygame.SRCALPHA)
        pygame.draw.ellipse(self.image, PURPLE, (8, 10, 28, 16))
        pygame.draw.rect(self.image, WHITE, (18, 0, 8, 10), border_radius=2)
        pygame.draw.polygon(self.image, RED, [(22, 34), (16, 26), (28, 26)])
        pygame.draw.circle(self.image, (230, 200, 230), (30, 16), 3)
        sw, sh = pygame.display.get_surface().get_size()
        self.rect = self.image.get_rect(center=(random.randint(60, max(60, sw-60)), -40))
        self.speedy = ENEMYSHIP_SPEED
        self.shoot_cooldown = 900
        self.last_shot = pygame.time.get_ticks()

    def update(self):
        sw, sh = pygame.display.get_surface().get_size()
        self.rect.y += self.speedy
        if self.rect.top > sh + 40:
            self.kill()
        now = pygame.time.get_ticks()
        if now - self.last_shot > self.shoot_cooldown:
            self.last_shot = now
            eb = EnemyBullet(self.rect.centerx, self.rect.bottom)
            game.all_sprites.add(eb)
            game.enemy_bullets.add(eb)

class EnemyBullet(pygame.sprite.Sprite):
    def __init__(self, x, y):
        super().__init__()
        self.image = pygame.Surface((6, 12), pygame.SRCALPHA)
        pygame.draw.rect(self.image, PURPLE, (0, 0, 6, 12), border_radius=3)
        pygame.draw.rect(self.image, (220, 160, 240), (1, 2, 4, 8), border_radius=2)
        self.rect = self.image.get_rect(center=(x, y))
        self.speed = BULLET_SPEED - 2

    def update(self):
        sw, sh = pygame.display.get_surface().get_size()
        self.rect.y += self.speed
        if self.rect.top > sh:
            self.kill()

class LaserBeam(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        self.vertical = random.choice([True, False])
        sw, sh = pygame.display.get_surface().get_size()
        if self.vertical:
            x = random.randint(80, max(80, sw-80))
            laser_length = int(sh * 0.4)  # ok. 40% wysokości zamiast pełnej
            self.image = pygame.Surface((12, laser_length), pygame.SRCALPHA)
            pygame.draw.rect(self.image, (20, 220, 100), (4, 0, 4, laser_length))
            pygame.draw.rect(self.image, (10, 140, 60), (0, 0, 12, laser_length), 2)
            self.rect = self.image.get_rect(midtop=(x, -laser_length))
            self.speedy = LASER_SPEED * 2.5  # dużo szybciej niż wcześniej
        else:
            y = random.randint(80, max(80, sh-80))
            self.image = pygame.Surface((sw, 12), pygame.SRCALPHA)
            pygame.draw.rect(self.image, (20, 220, 100), (0, 4, sw, 4))
            pygame.draw.rect(self.image, (10, 140, 60), (0, 0, sw, 12), 2)
            self.rect = self.image.get_rect(midleft=(-sw//2, y))
            self.speedx = LASER_SPEED * 2.5

    def update(self):
        sw, sh = pygame.display.get_surface().get_size()
        if getattr(self, 'vertical', False):
            self.rect.y += self.speedy
            if self.rect.top > sh:
                self.kill()
        else:
            self.rect.x += self.speedx
            if self.rect.left > sw:
                self.kill()

class PowerUp(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        self.image = pygame.Surface((26, 26), pygame.SRCALPHA)
        pygame.draw.circle(self.image, ACCENT2, (13, 13), 13)
        pygame.draw.circle(self.image, WHITE, (13, 13), 8)
        pygame.draw.circle(self.image, YELLOW, (13, 13), 5)
        sw, sh = pygame.display.get_surface().get_size()
        self.rect = self.image.get_rect(center=(random.randint(40, max(40, sw-40)), -26))
        self.speedy = 3

    def update(self):
        sw, sh = pygame.display.get_surface().get_size()
        self.rect.y += self.speedy
        if self.rect.top > sh:
            self.kill()

# --- Game Class (UI scaling & layout handled here) ---
class Game:
    def __init__(self):
        self.fullscreen = True
        # choose a windowed index that approximates FHD if user goes windowed
        self.current_resolution_idx = 4  # default to 1600x900 in list (can be changed in settings)
        self.width, self.height = screen.get_size()

        self.reset_groups()
        self.player = Player()
        self.all_sprites.add(self.player)
        self.player_group.add(self.player)
        self.score = 0
        self.running = True
        self.state = 'menu'
        self.last_score_tick = pygame.time.get_ticks()
        self.last_difficulty_increase = pygame.time.get_ticks()

        # stars for background
        sw, sh = pygame.display.get_surface().get_size()
        self.stars = [(random.randint(0, sw - 1), random.randint(0, sh - 1), random.randint(1, 3)) for _ in range(140)]

        # create UI for current resolution
        self._create_buttons()
        self._setup_timers()

    def _create_buttons(self):
        sw, sh = pygame.display.get_surface().get_size()
        cx = sw // 2
        # main menu
        self.btn_start = Button((cx - 150, sh//2 - 100, 300, 64), "Start Game", MED_FONT)
        self.btn_quit = Button((cx - 150, sh//2 + 40, 300, 56), "Quit Game", MED_FONT, hover=RED)
        self.btn_controls = Button((cx - 150, sh//2 - 20, 140, 44), "Controls", SMALL_FONT, hover=ACCENT2)
        self.btn_settings = Button((cx + 10, sh//2 - 20, 140, 44), "Settings", SMALL_FONT)

        # pause menu
        self.btn_resume = Button((cx - 150, sh//2 + 30, 300, 56), "Resume", MED_FONT)
        self.btn_pause_main = Button((cx - 150, sh//2 + 100, 300, 48), "Main Menu", MED_FONT, hover=ACCENT2)

        # settings layout (we will space rows using computed layout)
        # placeholders; real positions set in draw_settings to avoid overlap
        self.btn_set_back = Button((cx - 110, sh - 100, 220, 44), "Back to Menu", MED_FONT)
        # small +/- buttons will be positioned near the labels in draw_settings
        self.btn_diff_dec = Button((0,0,56,44), "-", MED_FONT, hover=(180,100,100))
        self.btn_diff_inc = Button((0,0,56,44), "+", MED_FONT, hover=(100,180,120))
        self.btn_res_dec = Button((0,0,56,44), "-", MED_FONT, hover=(180,100,100))
        self.btn_res_inc = Button((0,0,56,44), "+", MED_FONT, hover=(100,180,120))
        self.btn_fullscreen = Button((0,0,220,44), f"Fullscreen: {'ON' if self.fullscreen else 'OFF'}", MED_FONT, hover=ACCENT2)

    def _setup_timers(self):
        self.AST_EVENT = pygame.USEREVENT + 1
        self.ES_EVENT = pygame.USEREVENT + 2
        self.LAS_EVENT = pygame.USEREVENT + 3
        self.PU_EVENT = pygame.USEREVENT + 4
        pygame.time.set_timer(self.AST_EVENT, SPAWN_RATE)
        pygame.time.set_timer(self.ES_EVENT, ENEMY_SPAWN_RATE)
        pygame.time.set_timer(self.LAS_EVENT, LASER_SPAWN_RATE)
        pygame.time.set_timer(self.PU_EVENT, POWERUP_SPAWN_RATE)

    def reset_groups(self):
        self.all_sprites = pygame.sprite.Group()
        self.asteroids = pygame.sprite.Group()
        self.bullets = pygame.sprite.Group()
        self.enemy_ships = pygame.sprite.Group()
        self.enemy_bullets = pygame.sprite.Group()
        self.lasers = pygame.sprite.Group()
        self.powerups = pygame.sprite.Group()
        self.player_group = pygame.sprite.Group()
        self.explosions = pygame.sprite.Group()

    def reset_game(self):
        self.reset_groups()
        self.player = Player()
        self.all_sprites.add(self.player)
        self.player_group.add(self.player)
        self.score = 0
        self.state = 'playing'
        self.last_score_tick = pygame.time.get_ticks()
        self.last_difficulty_increase = pygame.time.get_ticks()

    def spawn_asteroid(self):
        a = Asteroid()
        self.all_sprites.add(a)
        self.asteroids.add(a)

    def spawn_enemy(self):
        es = EnemyShip()
        self.all_sprites.add(es)
        self.enemy_ships.add(es)

    def spawn_laser(self):
        l = LaserBeam()
        self.all_sprites.add(l)
        self.lasers.add(l)

    def spawn_powerup(self):
        pu = PowerUp()
        self.all_sprites.add(pu)
        self.powerups.add(pu)

    def update_difficulty(self):
        global SPAWN_RATE, ENEMY_SPAWN_RATE, LASER_SPAWN_RATE
        now = pygame.time.get_ticks()
        if now - self.last_difficulty_increase >= DIFFICULTY_TIMER:
            SPAWN_RATE = max(100, SPAWN_RATE - 60)
            ENEMY_SPAWN_RATE = max(600, ENEMY_SPAWN_RATE - 120)
            LASER_SPAWN_RATE = max(700, LASER_SPAWN_RATE - 120)
            pygame.time.set_timer(self.AST_EVENT, SPAWN_RATE)
            pygame.time.set_timer(self.ES_EVENT, ENEMY_SPAWN_RATE)
            pygame.time.set_timer(self.LAS_EVENT, LASER_SPAWN_RATE)
            self.last_difficulty_increase = now

    def _add_explosion(self, center, color):
        e = Explosion(center, color)
        self.all_sprites.add(e)
        self.explosions.add(e)

    def handle_collisions(self):
        for asteroid in pygame.sprite.groupcollide(self.asteroids, self.bullets, False, True):
            asteroid.health -= 1
            if asteroid.health <= 0:
                self.score += 15 + int(asteroid.rect.width/2)
                self._add_explosion(asteroid.rect.center, RED)
                asteroid.kill()
            else:
                self.score += 5

        for es in pygame.sprite.groupcollide(self.enemy_ships, self.bullets, True, True):
            self.score += 30
            self._add_explosion(es.rect.center, PURPLE)

        for l in pygame.sprite.groupcollide(self.lasers, self.bullets, True, True):
            self.score += 10
            self._add_explosion(l.rect.center, GREEN)

        if pygame.sprite.spritecollide(self.player, self.asteroids, True):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.enemy_bullets, True):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.enemy_ships, True):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.lasers, False):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.powerups, True):
            self.player.health = min(self.player.health + 1, 5)
            self.score += 20

    def _player_damage(self):
        self.player.health -= 1
        self._add_explosion(self.player.rect.center, RED)
        if self.player.health <= 0:
            self.state = 'gameover'

    def draw_ui(self, surf):
        sw, sh = pygame.display.get_surface().get_size()
        # top panel
        pygame.draw.rect(surf, (14,16,22), (0, 0, sw, 72))
        # Title left/center? Only show small title in-game (main menu has big title)
        draw_text(surf, f"Score: {self.score}", MED_FONT, WHITE, 20, 18)
        # Health hearts - only current health (no empty hearts)
        hearts = " ".join(["❤"] * max(0, self.player.health))
        text_surface = SMALL_FONT.render(hearts, True, RED)
        tr = text_surface.get_rect()
        tr.topright = (sw - 22, 18)
        surf.blit(text_surface, tr)

    def draw_background(self, surf):
        sw, sh = pygame.display.get_surface().get_size()
        surf.fill(BLACK)
        # ensure stars exist and fit
        if not hasattr(self, 'stars') or len(self.stars) == 0:
            self.stars = [(random.randint(0, sw - 1), random.randint(0, sh - 1), random.randint(1, 3)) for _ in range(140)]
        for i, s in enumerate(self.stars):
            x = clamp(s[0], 0, sw-1)
            y = clamp(s[1], 0, sh-1)
            shade = min(255, s[2] * 80)
            surf.set_at((x, y), (shade, shade, min(255, s[2] * 100)))
            if i % 50 == 0:
                self.stars[i] = (x, y, s[2])

    # layout helper for settings so nothing overlaps
    def draw_settings(self, screen):
        sw, sh = pygame.display.get_surface().get_size()
        overlay_w, overlay_h = min(1000, sw - 200), min(600, sh - 200)
        overlay = pygame.Surface((overlay_w, overlay_h), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (8,10,14,230), overlay.get_rect(), border_radius=14)
        ox = (sw - overlay_w) // 2
        oy = (sh - overlay_h) // 2
        screen.blit(overlay, (ox, oy))

        padding_x = 48
        current_y = oy + 48
        line_h = 56  # zwiększony odstęp na wyeliminowanie nachodzenia

        draw_text(screen, "Settings", BIG_FONT, ACCENT, sw//2, current_y, center=True)
        current_y += 72

        # Asteroid spawn rate row
        label_x = ox + padding_x
        draw_text(screen, "Asteroid Spawn Rate (ms) - lower = harder", MED_FONT, WHITE, label_x, current_y)
        val_x = ox + overlay_w - padding_x
        val_text = f"{SPAWN_RATE} ms"
        draw_text(screen, val_text, MED_FONT, ACCENT2, val_x - 200, current_y, center=False)
        self.btn_diff_dec.rect.topleft = (val_x - 64, current_y - 6)
        self.btn_diff_inc.rect.topleft = (val_x - 8, current_y - 6)
        self.btn_diff_dec.draw(screen)
        self.btn_diff_inc.draw(screen)
        current_y += line_h +12  # większy odstęp

        # Resolution row
        draw_text(screen, "Resolution (Windowed)", MED_FONT, WHITE, label_x, current_y)
        res_str = f"{RESOLUTION_OPTIONS[self.current_resolution_idx][0]} x {RESOLUTION_OPTIONS[self.current_resolution_idx][1]}"
        draw_text(screen, res_str, MED_FONT, ACCENT2, val_x - 225, current_y)
        self.btn_res_dec.rect.topleft = (val_x - 64, current_y - 6)
        self.btn_res_inc.rect.topleft = (val_x - 8, current_y - 6)
        self.btn_res_dec.draw(screen)
        self.btn_res_inc.draw(screen)
        current_y += line_h + 12

        # Fullscreen toggle
        self.btn_fullscreen.rect.topleft = (ox + overlay_w - padding_x - self.btn_fullscreen.rect.width, current_y - 6)
        draw_text(screen, "Fullscreen (toggle)", MED_FONT, WHITE, label_x, current_y)
        self.btn_fullscreen.draw(screen)
        current_y += line_h + 12

        # Tips etc.
        draw_text(screen, "Tips:", MED_FONT, ACCENT2, label_x, current_y)
        current_y += 30
        draw_text(screen, "- Use Q to dash (directional). Dash has cooldown.", SMALL_FONT, (200,200,200), label_x, current_y)
        current_y += 26
        draw_text(screen, "- Changes to windowed resolution require toggling fullscreen to apply properly.", SMALL_FONT, (200,200,200), label_x, current_y)
        current_y += 26

        self.btn_set_back.rect.topleft = (ox + (overlay_w - self.btn_set_back.rect.width) // 2, oy + overlay_h - 72)
        self.btn_set_back.draw(screen)

    def handle_collisions(self):
        # Dash destroys asteroids and green lasers
        if self.player.is_dashing:
            hit_asteroids = pygame.sprite.spritecollide(self.player, self.asteroids, True)
            for asteroid in hit_asteroids:
                self.score += 25 + int(asteroid.rect.width / 2)
                self._add_explosion(asteroid.rect.center, RED)
            hit_lasers = pygame.sprite.spritecollide(self.player, self.lasers, True)
            for laser in hit_lasers:
                self.score += 15
                self._add_explosion(laser.rect.center, GREEN)

        for asteroid in pygame.sprite.groupcollide(self.asteroids, self.bullets, False, True):
            asteroid.health -= 1
            if asteroid.health <= 0:
                self.score += 15 + int(asteroid.rect.width / 2)
                self._add_explosion(asteroid.rect.center, RED)
                asteroid.kill()
            else:
                self.score += 5

        for es in pygame.sprite.groupcollide(self.enemy_ships, self.bullets, True, True):
            self.score += 30
            self._add_explosion(es.rect.center, PURPLE)

        for l in pygame.sprite.groupcollide(self.lasers, self.bullets, True, True):
            self.score += 10
            self._add_explosion(l.rect.center, GREEN)

        if pygame.sprite.spritecollide(self.player, self.asteroids, True):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.enemy_bullets, True):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.enemy_ships, True):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.lasers, False):
            self._player_damage()
        if pygame.sprite.spritecollide(self.player, self.powerups, True):
            self.player.health = min(self.player.health + 1, 5)
            self.score += 20

# Create game
game = Game()

# Main loop
while game.running:
    dt = clock.tick(FPS)
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            game.running = False

        # spawn timers
        if event.type == game.AST_EVENT and game.state == 'playing':
            game.spawn_asteroid()
        elif event.type == game.ES_EVENT and game.state == 'playing':
            game.spawn_enemy()
        elif event.type == game.LAS_EVENT and game.state == 'playing':
            game.spawn_laser()
        elif event.type == game.PU_EVENT and game.state == 'playing':
            game.spawn_powerup()

        # Input handling by state
        if game.state == 'menu':
            if event.type == pygame.MOUSEBUTTONDOWN:
                if game.btn_start.clicked(event):
                    game.reset_game()
                elif game.btn_quit.clicked(event):
                    game.running = False
                elif game.btn_controls.clicked(event):
                    game.state = 'controls'
                elif game.btn_settings.clicked(event):
                    game.state = 'settings'

        elif game.state == 'settings':
            # buttons in settings: diff +/- , res +/- , fullscreen toggle, back
            if event.type == pygame.MOUSEBUTTONDOWN:
                if game.btn_set_back.clicked(event):
                    game.state = 'menu'
                elif game.btn_diff_dec.clicked(event):
                    # increase spawn interval (make easier)
                    SPAWN_RATE = min(3000, SPAWN_RATE - 100)
                    pygame.time.set_timer(game.AST_EVENT, SPAWN_RATE)
                elif game.btn_diff_inc.clicked(event):
                    SPAWN_RATE = max(100, SPAWN_RATE + 100)
                    pygame.time.set_timer(game.AST_EVENT, SPAWN_RATE)

                elif game.btn_res_dec.clicked(event) and not game.fullscreen:
                    game.current_resolution_idx = max(0, game.current_resolution_idx - 1)
                    game.width, game.height = RESOLUTION_OPTIONS[game.current_resolution_idx]
                    screen = pygame.display.set_mode((game.width, game.height))
                    game._create_buttons()
                elif game.btn_res_inc.clicked(event) and not game.fullscreen:
                    game.current_resolution_idx = min(len(RESOLUTION_OPTIONS) - 1, game.current_resolution_idx + 1)
                    game.width, game.height = RESOLUTION_OPTIONS[game.current_resolution_idx]
                    screen = pygame.display.set_mode((game.width, game.height))
                    game._create_buttons()

                elif game.btn_fullscreen.clicked(event):
                    # toggle fullscreen and update UI/positions
                    game.fullscreen = not game.fullscreen
                    if game.fullscreen:
                        info = pygame.display.Info()
                        game.width, game.height = info.current_w, info.current_h
                        screen = pygame.display.set_mode((game.width, game.height), pygame.FULLSCREEN)
                        game.btn_fullscreen.text = "Fullscreen: ON"
                    else:
                        game.width, game.height = RESOLUTION_OPTIONS[game.current_resolution_idx]
                        screen = pygame.display.set_mode((game.width, game.height))
                        game.btn_fullscreen.text = "Fullscreen: OFF"
                    # refresh sizes and UI
                    game._create_buttons()
                    sw, sh = pygame.display.get_surface().get_size()
                    game.stars = [(random.randint(0, sw - 1), random.randint(0, sh - 1), random.randint(1, 3)) for _ in range(140)]

            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                game.state = 'menu'

        elif game.state == 'controls':
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                game.state = 'menu'

        elif game.state in ('playing', 'paused', 'gameover'):
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    game.state = 'paused' if game.state == 'playing' else 'playing'
                elif event.key == pygame.K_p:
                    game.state = 'paused' if game.state == 'playing' else 'playing'
                elif event.key == pygame.K_r and game.state == 'gameover':
                    game.reset_game()
                elif event.key == pygame.K_SPACE and game.state == 'playing':
                    game.player.shoot()
                elif event.key == pygame.K_q and game.state == 'playing':
                    game.player.dash()

            # pause menu clickable buttons
            if game.state == 'paused' and event.type == pygame.MOUSEBUTTONDOWN:
                if game.btn_resume.clicked(event):
                    game.state = 'playing'
                elif game.btn_pause_main.clicked(event):
                    game.state = 'menu'

    keys = pygame.key.get_pressed()

    if game.state == 'playing':
        game.update_difficulty()
        game.player.update(keys)
        game.all_sprites.update()
        game.handle_collisions()
        now = pygame.time.get_ticks()
        if now - game.last_score_tick >= 500:
            game.score += 1
            game.last_score_tick = now

    # Draw
    game.draw_background(screen)
    game.all_sprites.draw(screen)
    game.draw_ui(screen)

    sw, sh = pygame.display.get_surface().get_size()

    # Main menu
    if game.state == 'menu':
        panel_w, panel_h = min(1000, sw - 200), min(640, sh - 240)
        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        pygame.draw.rect(panel, (6, 8, 12, 220), panel.get_rect(), border_radius=16)
        panel_pos = ((sw - panel_w) // 2, (sh - panel_h) // 2)
        screen.blit(panel, panel_pos)
        draw_text(screen, "SpaceMash", TITLE_FONT, ACCENT, sw//2, panel_pos[1] + 80, center=True)
        draw_text(screen, "Click a button or use keyboard", SMALL_FONT, (170,180,200), sw//2, panel_pos[1] + 140, center=True)
        # draw buttons
        game.btn_start.draw(screen)
        game.btn_quit.draw(screen)
        game.btn_controls.draw(screen)
        game.btn_settings.draw(screen)

    elif game.state == 'settings':
        game.draw_settings(screen)

    elif game.state == 'controls':
        overlay_w, overlay_h = min(900, sw-160), min(520, sh-160)
        overlay = pygame.Surface((overlay_w, overlay_h), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (10,12,18,230), overlay.get_rect(), border_radius=14)
        screen.blit(overlay, ((sw-overlay_w)//2, (sh-overlay_h)//2))
        draw_text(screen, "Controls", BIG_FONT, ACCENT, sw//2, (sh-overlay_h)//2 + 60, center=True)
        start_x = (sw-overlay_w)//2 + 40
        draw_text(screen, "Move: Arrow keys or WASD", MED_FONT, WHITE, start_x, (sh-overlay_h)//2 + 140)
        draw_text(screen, "Shoot: Space (hold for rapid fire)", MED_FONT, WHITE, start_x, (sh-overlay_h)//2 + 190)
        draw_text(screen, "Dash: Q (dash in movement direction)", MED_FONT, WHITE, start_x, (sh-overlay_h)//2 + 240)
        draw_text(screen, "Pause: P or ESC", MED_FONT, WHITE, start_x, (sh-overlay_h)//2 + 290)
        draw_text(screen, "Restart (in Game Over): R", MED_FONT, WHITE, start_x, (sh-overlay_h)//2 + 340)
        draw_text(screen, "Click or press ESC/ENTER to return", SMALL_FONT, (170,180,200), sw//2, sh - 120, center=True)

    elif game.state == 'paused':
        s = pygame.Surface((sw, sh), pygame.SRCALPHA)
        s.fill((6,6,8,140))
        screen.blit(s, (0,0))
        draw_text(screen, "PAUSED", BIG_FONT, ACCENT, sw//2, sh//2 - 80, center=True)
        draw_text(screen, "Press P or ESC to resume", MED_FONT, (200,200,220), sw//2, sh//2 - 20, center=True)
        game.btn_resume.draw(screen)
        game.btn_pause_main.draw(screen)

    elif game.state == 'gameover':
        s = pygame.Surface((sw, sh), pygame.SRCALPHA)
        s.fill((6,6,8,180))
        screen.blit(s, (0, 0))
        draw_text(screen, "GAME OVER", BIG_FONT, RED, sw//2, sh//2 - 80, center=True)
        draw_text(screen, f"Final Score: {game.score}", MED_FONT, WHITE, sw//2, sh//2 - 10, center=True)
        draw_text(screen, "Press R to restart", SMALL_FONT, (180,180,200), sw//2, sh//2 + 50, center=True)

    pygame.display.flip()

pygame.quit()
sys.exit()
