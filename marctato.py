"""
🥔 MARCTATO - Un shoot'em up roguelike inspiré de Brotato
Survivez aux vagues d'ennemis dans une arène néon !

Contrôles:
  ZQSD / WASD / Flèches : Se déplacer
  ESPACE : Dash (esquive rapide avec invincibilité)
  Tir automatique vers l'ennemi le plus proche
  ESC : Quitter
"""

import pygame
import math
import random
import sys
import array
from enum import Enum

# ─── Constants ───────────────────────────────────────────────────────────────

WIDTH, HEIGHT = 1280, 720
FPS = 60

# Neon color palette
BG_COLOR = (8, 8, 18)
GRID_COLOR = (18, 18, 35)
PLAYER_COLOR = (0, 255, 200)
BULLET_COLOR = (255, 255, 100)
XP_COLOR = (100, 255, 120)
HEALTH_COLOR = (255, 60, 70)
HEALTH_BG = (60, 20, 20)
XP_BAR_COLOR = (80, 200, 255)
UI_TEXT = (210, 210, 230)
WAVE_COLOR = (255, 210, 60)
WHITE = (255, 255, 255)
LASER_COLOR = (50, 255, 255)
ORB_WPN_COLOR = (200, 120, 255)

ENEMY_COLORS= {
    "basic": (255, 80, 80),
    "fast": (255, 180, 50),
    "tank": (160, 60, 255),
    "shooter": (50, 180, 255),
    "boss": (255, 50, 200),
}


class State(Enum):
    MENU = 0
    PLAYING = 1
    UPGRADE = 2
    GAME_OVER = 3


# ─── Helpers ─────────────────────────────────────────────────────────────────

def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_seg_dist(ax, ay, bx, by, px, py):
    """Distance from point (px,py) to segment (ax,ay)-(bx,by)."""
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 0.001:
        return math.hypot(px - ax, py - ay)
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def draw_glow(surf, color, pos, radius, intensity=1.0):
    """Draw a circle with a soft glow halo."""
    d = int(radius * 4)
    if d < 4:
        return
    glow = pygame.Surface((d, d), pygame.SRCALPHA)
    cx, cy = d // 2, d // 2
    for i in range(3, 0, -1):
        a = int(25 * intensity * i / 3)
        r = int(radius + i * radius * 0.5)
        pygame.draw.circle(glow, (*color[:3], min(255, a)), (cx, cy), r)
    pygame.draw.circle(glow, (*color[:3], min(255, int(220 * intensity))), (cx, cy), int(radius))
    surf.blit(glow, (int(pos[0]) - cx, int(pos[1]) - cy), special_flags=pygame.BLEND_RGBA_ADD)


# ─── Sound generator (no external assets needed) ────────────────────────────

class SFX:
    """Procedurally-generated sound effects."""

    def __init__(self):
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
            self.enabled = True
        except Exception:
            self.enabled = False
            return
        self.shoot = self._tone(600, 0.06, 0.15, sweep=-300)
        self.hit = self._tone(200, 0.08, 0.2, sweep=-100)
        self.kill = self._tone(800, 0.12, 0.25, sweep=400)
        self.hurt = self._tone(150, 0.15, 0.3, sweep=-80)
        self.levelup = self._chord([523, 659, 784], 0.3, 0.25)
        self.pickup = self._tone(1200, 0.04, 0.1, sweep=400)
        self.dash_snd = self._tone(300, 0.1, 0.2, sweep=500)
        self.wave_start = self._chord([440, 554, 659], 0.4, 0.2)
        self.laser_snd = self._tone(900, 0.06, 0.08, sweep=200)
        self.orb_hit = self._tone(500, 0.05, 0.12, sweep=150)

    def _tone(self, freq, duration, vol=0.3, sweep=0, sr=44100):
        if not self.enabled:
            return None
        n = int(sr * duration)
        buf = array.array("h", [0] * n)
        for i in range(n):
            t = i / sr
            progress = i / n
            f = freq + sweep * progress
            decay = (1 - progress) ** 2
            val = int(32767 * vol * decay * math.sin(2 * math.pi * f * t))
            buf[i] = max(-32767, min(32767, val))
        return pygame.mixer.Sound(buffer=buf)

    def _chord(self, freqs, duration, vol=0.2, sr=44100):
        if not self.enabled:
            return None
        n = int(sr * duration)
        buf = array.array("h", [0] * n)
        for i in range(n):
            t = i / sr
            decay = (1 - i / n) ** 1.5
            val = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
            buf[i] = max(-32767, min(32767, int(32767 * vol * decay * val)))
        return pygame.mixer.Sound(buffer=buf)

    def play(self, sound):
        if self.enabled and sound:
            sound.play()


# ─── Particle ────────────────────────────────────────────────────────────────

class Particle:
    __slots__ = ("x", "y", "vx", "vy", "color", "size", "life", "max_life", "alive")

    def __init__(self, x, y, color, vel=None, size=3, lifetime=0.5):
        self.x, self.y = x, y
        self.color = color
        if vel:
            self.vx, self.vy = vel
        else:
            a = random.uniform(0, math.tau)
            s = random.uniform(60, 220)
            self.vx, self.vy = math.cos(a) * s, math.sin(a) * s
        self.size = size
        self.life = self.max_life = lifetime
        self.alive = True

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.97
        self.vy *= 0.97
        self.life -= dt
        if self.life <= 0:
            self.alive = False

    def draw(self, surf, shake):
        t = max(0, self.life / self.max_life)
        s = max(1, int(self.size * t))
        draw_glow(surf, self.color, (self.x + shake[0], self.y + shake[1]), s, t)


# ─── Floating text (damage numbers, XP) ─────────────────────────────────────

class FloatText:
    def __init__(self, x, y, text, color=WHITE, duration=0.7):
        self.x, self.y = x, y
        self.text = str(text)
        self.color = color
        self.life = self.max_life = duration
        self.vy = -90
        self.alive = True

    def update(self, dt):
        self.y += self.vy * dt
        self.vy *= 0.95
        self.life -= dt
        if self.life <= 0:
            self.alive = False

    def draw(self, surf, font, shake):
        a = max(0, self.life / self.max_life)
        ts = font.render(self.text, True, self.color)
        ts.set_alpha(int(255 * a))
        surf.blit(ts, (int(self.x + shake[0]) - ts.get_width() // 2, int(self.y + shake[1])))


# ─── XP Orb ──────────────────────────────────────────────────────────────────

class XPOrb:
    __slots__ = ("x", "y", "value", "radius", "alive", "phase", "attracted")

    def __init__(self, x, y, value=1):
        self.x, self.y = x, y
        self.value = value
        self.radius = 3 + value
        self.alive = True
        self.phase = random.uniform(0, math.tau)
        self.attracted = False

    def update(self, dt, px, py, pickup_range):
        self.phase += dt * 6
        d = dist((self.x, self.y), (px, py))
        if d < pickup_range:
            self.attracted = True
        if self.attracted:
            speed = 500
            if d > 1:
                self.x += (px - self.x) / d * speed * dt
                self.y += (py - self.y) / d * speed * dt
            if d < 18:
                self.alive = False
                return self.value
        return 0

    def draw(self, surf, shake):
        p = 0.7 + 0.3 * math.sin(self.phase)
        draw_glow(surf, XP_COLOR, (self.x + shake[0], self.y + shake[1]), int(self.radius * p), p)


# ─── Bullet ──────────────────────────────────────────────────────────────────

class Bullet:
    def __init__(self, x, y, angle, speed=600, damage=10, color=BULLET_COLOR, piercing=False):
        self.x, self.y = x, y
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.damage = damage
        self.color = color
        self.radius = 4
        self.alive = True
        self.life = 2.0
        self.trail = []
        self.piercing = piercing

    def update(self, dt):
        self.trail.append((self.x, self.y))
        if len(self.trail) > 6:
            self.trail.pop(0)
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.life -= dt
        if self.life <= 0 or not (-60 < self.x < WIDTH + 60 and -60 < self.y < HEIGHT + 60):
            self.alive = False

    def draw(self, surf, shake):
        sx, sy = shake
        for i, (tx, ty) in enumerate(self.trail):
            t = (i + 1) / len(self.trail) * 0.4
            draw_glow(surf, self.color, (tx + sx, ty + sy), max(1, int(self.radius * t)), t)
        draw_glow(surf, self.color, (self.x + sx, self.y + sy), self.radius, 1.0)


# ─── Orbital Weapon (orbs rotating around player) ───────────────────────────

class OrbitalWeapon:
    ORBIT_RADIUS = 70
    ORB_RADIUS = 10
    SPEED = 2.8  # rad/s

    def __init__(self):
        self.count = 0
        self.angle = 0.0
        self.damage = 18
        self.hit_timers = []  # per-orb cooldowns

    def add_orbs(self, n=2):
        for _ in range(n):
            self.count += 1
            self.hit_timers.append(0.0)

    def positions(self, px, py):
        if self.count == 0:
            return []
        step = math.tau / self.count
        return [(px + math.cos(self.angle + i * step) * self.ORBIT_RADIUS,
                 py + math.sin(self.angle + i * step) * self.ORBIT_RADIUS)
                for i in range(self.count)]


# ─── Laser Weapon (continuous piercing beam) ─────────────────────────────────

class LaserWeapon:
    MAX_RANGE = 700

    def __init__(self):
        self.active = False
        self.damage = 35
        self.tick_rate = 1.0  # 1 shot per second
        self.tick_timer = 0.0
        self.width = 8
        self.angle = 0.0
        self.visible = False


# ─── Enemy ───────────────────────────────────────────────────────────────────

ENEMY_DEFS = {
    "basic":   {"hp": 30,  "spd": 85,  "rad": 12, "dmg": 10, "xp": 1},
    "fast":    {"hp": 18,  "spd": 170, "rad": 9,  "dmg": 8,  "xp": 1},
    "tank":    {"hp": 90,  "spd": 50,  "rad": 22, "dmg": 18, "xp": 3},
    "shooter": {"hp": 25,  "spd": 55,  "rad": 11, "dmg": 6,  "xp": 2},
    "boss":    {"hp": 500, "spd": 35,  "rad": 38, "dmg": 25, "xp": 15},
}


class Enemy:
    def __init__(self, x, y, kind="basic", wave=1):
        self.x, self.y = x, y
        self.kind = kind
        d = ENEMY_DEFS[kind]
        scale = 1 + (wave - 1) * 0.15
        self.max_hp = d["hp"] * scale
        self.hp = self.max_hp
        self.speed = d["spd"] * (1 + (wave - 1) * 0.04)
        self.radius = d["rad"]
        self.dmg = d["dmg"] * scale
        self.xp = d["xp"]
        self.color = ENEMY_COLORS[kind]
        self.alive = True
        self.flash = 0
        self.atk_cd = 0
        self.shoot_cd = random.uniform(1.5, 3) if kind == "shooter" else 999
        self.angle = 0

    def update(self, dt, px, py):
        dx, dy = px - self.x, py - self.y
        d = max(1, math.hypot(dx, dy))
        self.angle = math.atan2(dy, dx)
        if self.kind == "shooter" and d < 220:
            self.x -= dx / d * self.speed * 0.4 * dt
            self.y -= dy / d * self.speed * 0.4 * dt
        else:
            self.x += dx / d * self.speed * dt
            self.y += dy / d * self.speed * dt
        self.flash = max(0, self.flash - dt * 6)
        self.atk_cd = max(0, self.atk_cd - dt)
        self.shoot_cd = max(0, self.shoot_cd - dt)

    def hit(self, dmg):
        self.hp -= dmg
        self.flash = 1.0
        if self.hp <= 0:
            self.alive = False
            return True
        return False

    def draw(self, surf, shake):
        sx, sy = shake
        px, py = int(self.x + sx), int(self.y + sy)
        c = self.color
        if self.flash > 0:
            f = self.flash
            c = (min(255, c[0] + int(155 * f)), min(255, c[1] + int(155 * f)), min(255, c[2] + int(155 * f)))

        r = self.radius
        if self.kind == "basic":
            draw_glow(surf, c, (px, py), r)
        elif self.kind == "fast":
            pts = [(px + math.cos(self.angle + i * math.tau / 3) * r,
                     py + math.sin(self.angle + i * math.tau / 3) * r) for i in range(3)]
            pygame.draw.polygon(surf, c, pts)
            draw_glow(surf, c, (px, py), r // 2, 0.3)
        elif self.kind == "tank":
            pts = [(px + math.cos(self.angle + i * math.tau / 6) * r,
                     py + math.sin(self.angle + i * math.tau / 6) * r) for i in range(6)]
            pygame.draw.polygon(surf, c, pts)
            draw_glow(surf, c, (px, py), r // 2, 0.4)
        elif self.kind == "shooter":
            pts = [(px, py - r), (px + r, py), (px, py + r), (px - r, py)]
            pygame.draw.polygon(surf, c, pts)
            draw_glow(surf, c, (px, py), r // 2, 0.3)
        elif self.kind == "boss":
            pts = []
            for i in range(10):
                a = self.angle + i * math.tau / 10
                rr = r if i % 2 == 0 else r * 0.5
                pts.append((px + math.cos(a) * rr, py + math.sin(a) * rr))
            pygame.draw.polygon(surf, c, pts)
            draw_glow(surf, c, (px, py), r, 0.5)

        # health bar
        if self.hp < self.max_hp:
            bw = r * 2
            bx, by = px - r, py - r - 8
            pygame.draw.rect(surf, HEALTH_BG, (bx, by, bw, 3))
            pygame.draw.rect(surf, HEALTH_COLOR, (bx, by, max(0, int(bw * self.hp / self.max_hp)), 3))


# ─── Player ──────────────────────────────────────────────────────────────────

class Player:
    def __init__(self):
        self.x, self.y = WIDTH / 2, HEIGHT / 2
        self.radius = 16
        self.speed = 210
        self.max_hp = 100
        self.hp = self.max_hp
        self.damage = 12
        self.fire_rate = 3.0
        self.fire_cd = 0
        self.armor = 0
        self.pickup_range = 90
        self.xp = 0
        self.level = 1
        self.xp_next = 10
        self.weapons = 1
        self.alive = True
        self.flash = 0
        self.angle = 0
        self.dash_cd = 0
        self.dash_time = 0
        self.invuln = 0
        self.regen = 0  # hp per second

    def update(self, dt, keys):
        dx = dy = 0
        if keys[pygame.K_w] or keys[pygame.K_z] or keys[pygame.K_UP]:
            dy -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            dy += 1
        if keys[pygame.K_a] or keys[pygame.K_q] or keys[pygame.K_LEFT]:
            dx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            dx += 1

        if dx or dy:
            d = math.hypot(dx, dy)
            spd = self.speed * (3 if self.dash_time > 0 else 1)
            self.x += dx / d * spd * dt
            self.y += dy / d * spd * dt
            self.angle = math.atan2(dy, dx)

        self.x = max(self.radius, min(WIDTH - self.radius, self.x))
        self.y = max(self.radius, min(HEIGHT - self.radius, self.y))

        self.fire_cd = max(0, self.fire_cd - dt)
        self.flash = max(0, self.flash - dt * 6)
        self.dash_cd = max(0, self.dash_cd - dt)
        self.dash_time = max(0, self.dash_time - dt)
        self.invuln = max(0, self.invuln - dt)

        # Regen
        if self.regen > 0:
            self.hp = min(self.max_hp, self.hp + self.regen * dt)

    def dash(self):
        if self.dash_cd <= 0:
            self.dash_time = 0.15
            self.dash_cd = 1.8
            self.invuln = 0.25
            return True
        return False

    def take_damage(self, raw):
        if self.invuln > 0:
            return 0
        actual = max(1, raw - self.armor)
        self.hp -= actual
        self.flash = 1.0
        self.invuln = 0.25
        if self.hp <= 0:
            self.alive = False
        return actual

    def add_xp(self, amount):
        self.xp += amount
        levels = 0
        while self.xp >= self.xp_next:
            self.xp -= self.xp_next
            self.level += 1
            self.xp_next = int(self.xp_next * 1.4) + 5
            levels += 1
        return levels

    def fire(self, enemies, bullets):
        if self.fire_cd > 0 or not enemies:
            return False
        self.fire_cd = 1.0 / self.fire_rate
        nearest = min(enemies, key=lambda e: dist((self.x, self.y), (e.x, e.y)))
        a = math.atan2(nearest.y - self.y, nearest.x - self.x) + random.uniform(-0.04, 0.04)
        # Salvo: all bullets same direction, spread perpendicular
        perp = a + math.pi / 2
        spacing = 12
        for i in range(self.weapons):
            offset = (i - (self.weapons - 1) / 2) * spacing
            bx = self.x + math.cos(perp) * offset
            by = self.y + math.sin(perp) * offset
            bullets.append(Bullet(bx, by, a, damage=self.damage))
        return True

    def draw(self, surf, shake, tick):
        sx, sy = shake
        px, py = int(self.x + sx), int(self.y + sy)
        c = PLAYER_COLOR
        if self.flash > 0:
            f = self.flash
            c = (min(255, c[0] + int(100 * f)), min(255, c[1] + int(100 * f)), min(255, c[2] + int(100 * f)))

        # Pickup range indicator (subtle)
        pr_alpha = 15 + 10 * math.sin(tick * 2)
        pr_surf = pygame.Surface((self.pickup_range * 2, self.pickup_range * 2), pygame.SRCALPHA)
        pygame.draw.circle(pr_surf, (*XP_COLOR, int(pr_alpha)), (self.pickup_range, self.pickup_range), self.pickup_range, 1)
        surf.blit(pr_surf, (px - self.pickup_range, py - self.pickup_range))

        # Invulnerability flicker
        if self.invuln > 0 and int(self.invuln * 20) % 2:
            return

        draw_glow(surf, c, (px, py), self.radius)

        # Direction dot
        ix = px + math.cos(self.angle) * (self.radius + 6)
        iy = py + math.sin(self.angle) * (self.radius + 6)
        pygame.draw.circle(surf, WHITE, (int(ix), int(iy)), 3)

        # Dash cooldown arc
        if self.dash_cd > 0:
            ratio = 1 - self.dash_cd / 1.8
            rect = (px - self.radius - 6, py - self.radius - 6, (self.radius + 6) * 2, (self.radius + 6) * 2)
            pygame.draw.arc(surf, (80, 80, 255), rect, -math.pi / 2, -math.pi / 2 + ratio * math.tau, 2)
        else:
            rect = (px - self.radius - 6, py - self.radius - 6, (self.radius + 6) * 2, (self.radius + 6) * 2)
            pygame.draw.arc(surf, (120, 120, 255), rect, 0, math.tau, 1)


# ─── Stat upgrade pool (weapon upgrades are generated dynamically) ────────────

STAT_POOL = [
    ("💪 Dégâts +",     lambda p: f"+30% ({int(p.damage)}→{int(p.damage*1.3)})",   lambda p: setattr(p, "damage", p.damage * 1.3)),
    ("🔥 Cadence +",    lambda p: f"+25% cadence de tir",                           lambda p: setattr(p, "fire_rate", p.fire_rate * 1.25)),
    ("💨 Vitesse +",    lambda p: f"+20% vitesse",                                  lambda p: setattr(p, "speed", p.speed * 1.2)),
    ("❤️ Vie max +",    lambda p: f"+25 PV ({int(p.max_hp)}→{int(p.max_hp+25)})",  lambda p: (setattr(p, "max_hp", p.max_hp + 25), setattr(p, "hp", min(p.hp + 25, p.max_hp)))),
    ("🛡️ Armure +",     lambda p: f"+3 armure ({int(p.armor)}→{int(p.armor+3)})",   lambda p: setattr(p, "armor", p.armor + 3)),
    ("🧲 Magnétisme",   lambda p: f"+50% portée ramassage",                         lambda p: setattr(p, "pickup_range", p.pickup_range * 1.5)),
    ("💚 Soin",         lambda p: f"Restaure 35% vie",                              lambda p: setattr(p, "hp", min(p.max_hp, p.hp + p.max_hp * 0.35))),
    ("💖 Régénération", lambda p: f"+2 vie/s ({p.regen:.0f}→{p.regen+2:.0f})",      lambda p: setattr(p, "regen", p.regen + 2)),
]


# ─── Main Game ───────────────────────────────────────────────────────────────

class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("🥔 Marctato — Survivez !")
        self.clock = pygame.time.Clock()

        # Fonts — try emoji-capable first, fall back gracefully
        for name in ("Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", "Arial"):
            self.font_big = pygame.font.SysFont(name, 50, bold=True)
            if self.font_big:
                break
        self.font_med = pygame.font.SysFont(name, 28)
        self.font_sm = pygame.font.SysFont(name, 18)
        self.font_dmg = pygame.font.SysFont("Arial", 15, bold=True)

        self.sfx = SFX()
        self.state = State.MENU
        self.tick = 0  # global time for animations
        self._reset()

    # ── Reset ────────────────────────────────────────────────────────────

    def _reset(self):
        self.player = Player()
        self.enemies: list[Enemy] = []
        self.bullets: list[Bullet] = []
        self.enemy_bullets: list[Bullet] = []
        self.particles: list[Particle] = []
        self.orbs: list[XPOrb] = []
        self.floats: list[FloatText] = []
        self.laser = LaserWeapon()
        self.orbital = OrbitalWeapon()
        self.wave = 0
        self.wave_timer = 0
        self.wave_dur = 20
        self.to_spawn = 0
        self.spawn_cd = 0
        self.shake = [0.0, 0.0]
        self.shake_pow = 0.0
        self.kills = 0
        self.time_alive = 0
        self.pending_lvls = 0
        self.upgrades = []
        self.sel = 0
        self.wave_msg_t = 0
        self.wave_clear_t = 0

    # ── Wave management ──────────────────────────────────────────────────

    def _start_wave(self):
        self.wave += 1
        self.wave_timer = self.wave_dur
        self.to_spawn = 10 + self.wave * 6
        self.spawn_cd = 0
        self.wave_msg_t = 2.5
        self.sfx.play(self.sfx.wave_start)

    def _spawn_enemy(self):
        side = random.randint(0, 3)
        margin = 40
        if side == 0:
            x, y = random.randint(0, WIDTH), -margin
        elif side == 1:
            x, y = WIDTH + margin, random.randint(0, HEIGHT)
        elif side == 2:
            x, y = random.randint(0, WIDTH), HEIGHT + margin
        else:
            x, y = -margin, random.randint(0, HEIGHT)

        pool = ["basic"]
        if self.wave >= 2:
            pool += ["fast"] * 2
        if self.wave >= 3:
            pool += ["tank"]
        if self.wave >= 4:
            pool += ["shooter"] * 2
        # Boss every 3 waves, as last enemy
        if self.wave >= 5 and self.to_spawn == 1 and self.wave % 3 == 0:
            pool = ["boss"]

        self.enemies.append(Enemy(x, y, random.choice(pool), self.wave))

    # ── Effects helpers ──────────────────────────────────────────────────

    def _add_shake(self, power):
        self.shake_pow = max(self.shake_pow, power)

    def _burst(self, x, y, color, n=12, spd=(80, 250), sz=3, life=0.45):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(*spd)
            self.particles.append(Particle(x, y, color, (math.cos(a) * s, math.sin(a) * s), sz, life))

    def _on_kill(self, e):
        """Handle enemy death: particles, shake, sound, XP drops."""
        self.kills += 1
        self._burst(e.x, e.y, e.color, 22, (120, 350), 4, 0.6)
        self._add_shake(6)
        self.sfx.play(self.sfx.kill)
        for _ in range(e.xp):
            ox = e.x + random.uniform(-20, 20)
            oy = e.y + random.uniform(-20, 20)
            self.orbs.append(XPOrb(ox, oy, 1))

    # ── Upgrade screen ───────────────────────────────────────────────────

    def _show_upgrades(self):
        p = self.player

        # --- 2 stat upgrades ---
        picks = random.sample(STAT_POOL, 2)
        stats = [{"name": name, "desc": desc_fn(p), "fn": lambda _fn=fn: _fn(p), "cat": "stat"}
                 for name, desc_fn, fn in picks]

        # --- 1 weapon upgrade (contextual) ---
        wpn_pool = []
        wpn_pool.append({
            "name": "🔫 Projectile +",
            "desc": f"+1 projectile ({p.weapons} → {p.weapons + 1})",
            "fn": lambda: setattr(p, "weapons", p.weapons + 1),
            "cat": "weapon",
        })
        if not self.laser.active:
            wpn_pool.append({
                "name": "⚡ Laser",
                "desc": "Rayon perçant continu",
                "fn": lambda: setattr(self.laser, "active", True),
                "cat": "weapon",
            })
        else:
            wpn_pool.append({
                "name": "⚡ Laser +",
                "desc": f"Dégâts laser ×1.5",
                "fn": lambda: setattr(self.laser, "damage", self.laser.damage * 1.5),
                "cat": "weapon",
            })
        if self.orbital.count == 0:
            wpn_pool.append({
                "name": "🔮 Orbes",
                "desc": "2 orbes orbitales",
                "fn": lambda: self.orbital.add_orbs(2),
                "cat": "weapon",
            })
        else:
            wpn_pool.append({
                "name": "🔮 Orbe +",
                "desc": f"+1 orbe (→ {self.orbital.count + 1})",
                "fn": lambda: self.orbital.add_orbs(1),
                "cat": "weapon",
            })

        self.upgrades = stats + [random.choice(wpn_pool)]
        self.sel = 0
        self.state = State.UPGRADE
        self.sfx.play(self.sfx.levelup)

    # ── Update: PLAYING state ────────────────────────────────────────────

    def _update_play(self, dt, keys):
        p = self.player
        self.time_alive += dt
        p.update(dt, keys)

        # Dash trail particles
        if p.dash_time > 0:
            self._burst(p.x, p.y, (100, 150, 255), 3, (20, 60), 2, 0.25)

        # Auto-fire
        if p.fire(self.enemies, self.bullets):
            self.sfx.play(self.sfx.shoot)

        # Wave spawning
        self.wave_timer -= dt
        self.wave_msg_t = max(0, self.wave_msg_t - dt)
        self.wave_clear_t = max(0, self.wave_clear_t - dt)

        if self.to_spawn > 0:
            rate = max(0.12, 0.55 - self.wave * 0.03)
            self.spawn_cd -= dt
            if self.spawn_cd <= 0:
                self._spawn_enemy()
                self.to_spawn -= 1
                self.spawn_cd = rate

        # --- Enemy update ---
        for e in self.enemies:
            e.update(dt, p.x, p.y)

            # Shooter fires
            if e.kind == "shooter" and e.shoot_cd <= 0:
                a = math.atan2(p.y - e.y, p.x - e.x)
                self.enemy_bullets.append(Bullet(e.x, e.y, a, speed=280, damage=e.dmg, color=(255, 100, 100)))
                e.shoot_cd = random.uniform(1.8, 3.2)

            # Melee
            if dist((p.x, p.y), (e.x, e.y)) < p.radius + e.radius and e.atk_cd <= 0:
                dmg = p.take_damage(e.dmg)
                e.atk_cd = 0.5
                if dmg:
                    self._add_shake(6)
                    self._burst(p.x, p.y, HEALTH_COLOR, 6)
                    self.floats.append(FloatText(p.x, p.y - 10, f"-{int(dmg)}", HEALTH_COLOR))
                    self.sfx.play(self.sfx.hurt)

        # --- Player bullets vs enemies ---
        for b in self.bullets:
            b.update(dt)
            for e in self.enemies:
                if not e.alive:
                    continue
                if dist((b.x, b.y), (e.x, e.y)) < e.radius + b.radius:
                    killed = e.hit(b.damage)
                    if not b.piercing:
                        b.alive = False
                    self._burst(b.x, b.y, e.color, 6, sz=2, life=0.3)
                    self.floats.append(FloatText(e.x, e.y - e.radius, f"{int(b.damage)}", BULLET_COLOR))
                    self._add_shake(2)
                    self.sfx.play(self.sfx.hit)
                    if killed:
                        self._on_kill(e)
                    if not b.piercing:
                        break

        # --- Enemy bullets vs player ---
        for b in self.enemy_bullets:
            b.update(dt)
            if dist((b.x, b.y), (p.x, p.y)) < p.radius + b.radius:
                dmg = p.take_damage(b.damage)
                b.alive = False
                if dmg:
                    self._add_shake(5)
                    self._burst(p.x, p.y, HEALTH_COLOR, 5)
                    self.floats.append(FloatText(p.x, p.y, f"-{int(dmg)}", HEALTH_COLOR))
                    self.sfx.play(self.sfx.hurt)

        # --- XP orbs ---
        for o in self.orbs:
            xp = o.update(dt, p.x, p.y, p.pickup_range)
            if xp:
                lvls = p.add_xp(xp)
                self.sfx.play(self.sfx.pickup)
                if lvls:
                    self.pending_lvls += lvls
                    self._burst(p.x, p.y, XP_BAR_COLOR, 25, (100, 280), 4, 0.7)

        # --- Laser weapon ---
        if self.laser.active:
            if self.enemies:
                nearest = min(self.enemies, key=lambda e: dist((p.x, p.y), (e.x, e.y)))
                self.laser.angle = math.atan2(nearest.y - p.y, nearest.x - p.x)
                self.laser.visible = True
                self.laser.tick_timer -= dt
                if self.laser.tick_timer <= 0:
                    self.laser.tick_timer = self.laser.tick_rate
                    ex = p.x + math.cos(self.laser.angle) * self.laser.MAX_RANGE
                    ey = p.y + math.sin(self.laser.angle) * self.laser.MAX_RANGE
                    for e in self.enemies:
                        if not e.alive:
                            continue
                        d = point_seg_dist(p.x, p.y, ex, ey, e.x, e.y)
                        if d < e.radius + self.laser.width:
                            killed = e.hit(self.laser.damage)
                            self.floats.append(FloatText(e.x, e.y - e.radius,
                                                         f"{int(self.laser.damage)}", LASER_COLOR))
                            self._burst(e.x, e.y, LASER_COLOR, 3, sz=2, life=0.2)
                            self.sfx.play(self.sfx.laser_snd)
                            if killed:
                                self._on_kill(e)
            else:
                self.laser.visible = False

        # --- Orbital weapon ---
        if self.orbital.count > 0:
            self.orbital.angle += self.orbital.SPEED * dt
            positions = self.orbital.positions(p.x, p.y)
            for i, (ox, oy) in enumerate(positions):
                self.orbital.hit_timers[i] = max(0, self.orbital.hit_timers[i] - dt)
                if self.orbital.hit_timers[i] > 0:
                    continue
                for e in self.enemies:
                    if not e.alive:
                        continue
                    if dist((ox, oy), (e.x, e.y)) < self.orbital.ORB_RADIUS + e.radius:
                        killed = e.hit(self.orbital.damage)
                        self.orbital.hit_timers[i] = 0.3
                        self.floats.append(FloatText(e.x, e.y - e.radius,
                                                     f"{int(self.orbital.damage)}", ORB_WPN_COLOR))
                        self._burst(ox, oy, ORB_WPN_COLOR, 5, sz=2, life=0.25)
                        self._add_shake(2)
                        self.sfx.play(self.sfx.orb_hit)
                        if killed:
                            self._on_kill(e)
                        break

        # --- Particles & floats ---
        for x in self.particles:
            x.update(dt)
        for x in self.floats:
            x.update(dt)

        # --- Camera shake decay ---
        if self.shake_pow > 0.5:
            self.shake[0] = random.uniform(-self.shake_pow, self.shake_pow)
            self.shake[1] = random.uniform(-self.shake_pow, self.shake_pow)
            self.shake_pow *= 0.82
        else:
            self.shake_pow = 0
            self.shake = [0, 0]

        # --- Cleanup dead ---
        self.enemies = [e for e in self.enemies if e.alive]
        self.bullets = [b for b in self.bullets if b.alive]
        self.enemy_bullets = [b for b in self.enemy_bullets if b.alive]
        self.particles = [p for p in self.particles if p.alive]
        self.orbs = [o for o in self.orbs if o.alive]
        self.floats = [f for f in self.floats if f.alive]

        # --- Level-up: show upgrades immediately ---
        if self.pending_lvls > 0:
            self.pending_lvls -= 1
            self._show_upgrades()
            return

        # --- Wave end check ---
        wave_done = self.wave_timer <= 0 and self.to_spawn <= 0 and not self.enemies
        if wave_done:
            self._start_wave()

        # --- Player dead ---
        if not p.alive:
            self.state = State.GAME_OVER
            self._burst(p.x, p.y, PLAYER_COLOR, 40, (100, 400), 5, 1.0)

    # ─── Drawing ─────────────────────────────────────────────────────────

    def _draw_grid(self):
        sx, sy = self.shake
        g = 60
        for x in range(0, WIDTH + g, g):
            pygame.draw.line(self.screen, GRID_COLOR, (x + sx, 0), (x + sx, HEIGHT))
        for y in range(0, HEIGHT + g, g):
            pygame.draw.line(self.screen, GRID_COLOR, (0, y + sy), (WIDTH, y + sy))

    def _draw_ui(self):
        p = self.player
        # Health bar
        bx, by, bw, bh = 20, HEIGHT - 42, 220, 22
        pygame.draw.rect(self.screen, HEALTH_BG, (bx, by, bw, bh), border_radius=5)
        fill = max(0, p.hp / p.max_hp)
        c = HEALTH_COLOR if fill > 0.3 else (255, 120, 50)
        if fill > 0:
            pygame.draw.rect(self.screen, c, (bx, by, int(bw * fill), bh), border_radius=5)
        pygame.draw.rect(self.screen, (90, 90, 90), (bx, by, bw, bh), 2, border_radius=5)
        self.screen.blit(self.font_sm.render(f"HP {int(p.hp)}/{int(p.max_hp)}", True, WHITE), (bx + 6, by + 2))

        # XP bar
        xy = by - 22
        pygame.draw.rect(self.screen, (15, 25, 45), (bx, xy, bw, 14), border_radius=3)
        xf = p.xp / p.xp_next if p.xp_next else 0
        if xf > 0:
            pygame.draw.rect(self.screen, XP_BAR_COLOR, (bx, xy, int(bw * xf), 14), border_radius=3)
        self.screen.blit(self.font_sm.render(f"Niv. {p.level}", True, XP_BAR_COLOR), (bx + bw + 10, xy - 2))

        # Wave / timer
        wt = self.font_med.render(f"VAGUE {self.wave}", True, WAVE_COLOR)
        self.screen.blit(wt, (WIDTH // 2 - wt.get_width() // 2, 10))
        tt = self.font_sm.render(f"{int(max(0, self.wave_timer))}s", True, UI_TEXT)
        self.screen.blit(tt, (WIDTH // 2 - tt.get_width() // 2, 44))

        # Kills
        self.screen.blit(self.font_sm.render(f"Kills: {self.kills}", True, UI_TEXT), (WIDTH - 110, 15))

        # Stats column
        sy = 15
        for s in [f"ATK {int(p.damage)}", f"SPD {int(p.speed)}", f"ARM {int(p.armor)}", f"GUN x{p.weapons}",
                  *(["⚡ LASER"] if self.laser.active else []),
                  *(["🔮 ORBx" + str(self.orbital.count)] if self.orbital.count else [])]:
            self.screen.blit(self.font_sm.render(s, True, UI_TEXT), (15, sy))
            sy += 20

        # Dash indicator
        if p.dash_cd <= 0:
            dt = self.font_sm.render("[ESPACE] Dash", True, (120, 120, 255))
        else:
            dt = self.font_sm.render(f"Dash {p.dash_cd:.1f}s", True, (70, 70, 90))
        self.screen.blit(dt, (bx, by - 42))

        # Wave start announcement
        if self.wave_msg_t > 0:
            a = min(1, self.wave_msg_t)
            msg = self.font_big.render(f"— VAGUE {self.wave} —", True, WAVE_COLOR)
            msg.set_alpha(int(255 * a))
            self.screen.blit(msg, (WIDTH // 2 - msg.get_width() // 2, HEIGHT // 3))

    def _draw_upgrade(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))

        t = self.font_big.render(f"NIVEAU {self.player.level} !", True, XP_BAR_COLOR)
        self.screen.blit(t, (WIDTH // 2 - t.get_width() // 2, 80))
        st = self.font_med.render("Choisissez une amélioration", True, UI_TEXT)
        self.screen.blit(st, (WIDTH // 2 - st.get_width() // 2, 140))

        cw, ch = 300, 130
        gap = 25
        total_w = len(self.upgrades) * cw + (len(self.upgrades) - 1) * gap
        sx = WIDTH // 2 - total_w // 2
        sy = HEIGHT // 2 - ch // 2

        for i, u in enumerate(self.upgrades):
            x = sx + i * (cw + gap)
            sel = i == self.sel
            is_wpn = u.get("cat") == "weapon"
            bg = (50, 75, 110) if sel else ((45, 40, 25) if is_wpn else (30, 40, 60))
            bd = (WAVE_COLOR if is_wpn else XP_BAR_COLOR) if sel else ((100, 85, 50) if is_wpn else (70, 70, 90))
            pygame.draw.rect(self.screen, bg, (x, sy, cw, ch), border_radius=12)
            pygame.draw.rect(self.screen, bd, (x, sy, cw, ch), 3, border_radius=12)

            if sel:
                glow = pygame.Surface((cw + 24, ch + 24), pygame.SRCALPHA)
                glow_c = WAVE_COLOR if is_wpn else XP_BAR_COLOR
                pygame.draw.rect(glow, (*glow_c, 25), (0, 0, cw + 24, ch + 24), border_radius=18)
                self.screen.blit(glow, (x - 12, sy - 12))

            nt = self.font_med.render(u["name"], True, WHITE)
            self.screen.blit(nt, (x + cw // 2 - nt.get_width() // 2, sy + 30))
            dt = self.font_sm.render(u["desc"], True, UI_TEXT)
            self.screen.blit(dt, (x + cw // 2 - dt.get_width() // 2, sy + 78))
            tag = "ARME" if is_wpn else "STAT"
            tag_c = WAVE_COLOR if is_wpn else XP_BAR_COLOR
            tag_t = self.font_sm.render(tag, True, tag_c)
            self.screen.blit(tag_t, (x + cw // 2 - tag_t.get_width() // 2, sy + 8))

        ht = self.font_sm.render("← → Naviguer   ENTRÉE Choisir", True, (130, 130, 150))
        self.screen.blit(ht, (WIDTH // 2 - ht.get_width() // 2, sy + ch + 35))

    def _draw_laser(self, sk):
        if not self.laser.active or not self.laser.visible:
            return
        p = self.player
        px, py = p.x + sk[0], p.y + sk[1]
        ex = p.x + math.cos(self.laser.angle) * self.laser.MAX_RANGE + sk[0]
        ey = p.y + math.sin(self.laser.angle) * self.laser.MAX_RANGE + sk[1]
        pulse = 0.7 + 0.3 * math.sin(self.tick * 18)
        for w, b in [(20, 0.08 * pulse), (12, 0.2 * pulse), (6, 0.55 * pulse), (3, pulse)]:
            c = (int(LASER_COLOR[0] * b), int(LASER_COLOR[1] * b), int(LASER_COLOR[2] * b))
            pygame.draw.line(self.screen, c, (int(px), int(py)), (int(ex), int(ey)), w)

    def _draw_orbital(self, sk):
        if self.orbital.count == 0:
            return
        positions = self.orbital.positions(self.player.x, self.player.y)
        for i, (ox, oy) in enumerate(positions):
            pulse = 0.75 + 0.25 * math.sin(self.tick * 5 + i * 1.7)
            draw_glow(self.screen, ORB_WPN_COLOR,
                      (ox + sk[0], oy + sk[1]),
                      int(self.orbital.ORB_RADIUS * pulse), pulse)
            # orbit trail
            trail_angle = self.orbital.angle + i * math.tau / self.orbital.count - 0.4
            tx = self.player.x + math.cos(trail_angle) * self.orbital.ORBIT_RADIUS + sk[0]
            ty = self.player.y + math.sin(trail_angle) * self.orbital.ORBIT_RADIUS + sk[1]
            draw_glow(self.screen, ORB_WPN_COLOR, (tx, ty),
                      int(self.orbital.ORB_RADIUS * 0.5), 0.25)

    def _draw_menu(self):
        self.screen.fill(BG_COLOR)
        self._draw_grid()

        # Animated background particles
        t = self.tick
        for i in range(8):
            px = WIDTH / 2 + math.cos(t * 0.5 + i * 0.8) * 200
            py = HEIGHT / 2 + math.sin(t * 0.7 + i * 1.1) * 150
            c = [PLAYER_COLOR, HEALTH_COLOR, XP_BAR_COLOR, WAVE_COLOR][i % 4]
            draw_glow(self.screen, c, (px, py), 20 + 10 * math.sin(t + i), 0.15)

        title = self.font_big.render("MARCTATO", True, PLAYER_COLOR)
        self.screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 3 - 50))
        sub = self.font_med.render("Survivez aux vagues d'ennemis !", True, UI_TEXT)
        self.screen.blit(sub, (WIDTH // 2 - sub.get_width() // 2, HEIGHT // 3 + 20))

        start = self.font_med.render("Appuyez sur ENTRÉE pour jouer", True, WAVE_COLOR)
        start.set_alpha(int(140 + 115 * math.sin(t * 3)))
        self.screen.blit(start, (WIDTH // 2 - start.get_width() // 2, HEIGHT // 2 + 50))

        ctrls = [
            "ZQSD / WASD / Flèches — Se déplacer",
            "ESPACE — Dash (esquive rapide)",
            "Tir automatique vers l'ennemi le plus proche",
        ]
        cy = HEIGHT // 2 + 130
        for c in ctrls:
            ct = self.font_sm.render(c, True, (100, 100, 120))
            self.screen.blit(ct, (WIDTH // 2 - ct.get_width() // 2, cy))
            cy += 24

    def _draw_gameover(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        t = self.font_big.render("GAME OVER", True, HEALTH_COLOR)
        self.screen.blit(t, (WIDTH // 2 - t.get_width() // 2, HEIGHT // 3 - 10))

        stats = [
            f"Vague atteinte :  {self.wave}",
            f"Ennemis tués :  {self.kills}",
            f"Temps survécu :  {int(self.time_alive)}s",
            f"Niveau atteint :  {self.player.level}",
        ]
        sy = HEIGHT // 2 - 30
        for s in stats:
            st = self.font_med.render(s, True, UI_TEXT)
            self.screen.blit(st, (WIDTH // 2 - st.get_width() // 2, sy))
            sy += 40

        r = self.font_med.render("ENTRÉE pour recommencer", True, WAVE_COLOR)
        r.set_alpha(int(140 + 115 * math.sin(self.tick * 3)))
        self.screen.blit(r, (WIDTH // 2 - r.get_width() // 2, sy + 30))

    # ─── Main loop ───────────────────────────────────────────────────────

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)
            self.tick += dt
            keys = pygame.key.get_pressed()

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        if self.state == State.PLAYING:
                            self.state = State.MENU
                            self._reset()
                        else:
                            running = False

                    elif self.state == State.MENU:
                        if ev.key == pygame.K_RETURN:
                            self._reset()
                            self.state = State.PLAYING
                            self._start_wave()

                    elif self.state == State.PLAYING:
                        if ev.key == pygame.K_SPACE:
                            if self.player.dash():
                                self.sfx.play(self.sfx.dash_snd)

                    elif self.state == State.UPGRADE:
                        if ev.key in (pygame.K_LEFT, pygame.K_a, pygame.K_q):
                            self.sel = max(0, self.sel - 1)
                        elif ev.key in (pygame.K_RIGHT, pygame.K_d):
                            self.sel = min(len(self.upgrades) - 1, self.sel + 1)
                        elif ev.key == pygame.K_RETURN:
                            self.upgrades[self.sel]["fn"]()
                            self.state = State.PLAYING

                    elif self.state == State.GAME_OVER:
                        if ev.key == pygame.K_RETURN:
                            self._reset()
                            self.state = State.MENU

            # --- Update ---
            if self.state == State.PLAYING:
                self._update_play(dt, keys)

            # --- Draw ---
            self.screen.fill(BG_COLOR)

            if self.state == State.MENU:
                self._draw_menu()
            else:
                self._draw_grid()
                sk = tuple(self.shake)
                self._draw_laser(sk)
                for o in self.orbs:
                    o.draw(self.screen, sk)
                for b in self.bullets:
                    b.draw(self.screen, sk)
                for b in self.enemy_bullets:
                    b.draw(self.screen, sk)
                for e in self.enemies:
                    e.draw(self.screen, sk)
                self._draw_orbital(sk)
                if self.player.alive:
                    self.player.draw(self.screen, sk, self.tick)
                for p in self.particles:
                    p.draw(self.screen, sk)
                for f in self.floats:
                    f.draw(self.screen, self.font_dmg, sk)
                self._draw_ui()

                if self.state == State.UPGRADE:
                    self._draw_upgrade()
                elif self.state == State.GAME_OVER:
                    self._draw_gameover()

            pygame.display.flip()

        pygame.quit()
        sys.exit()


# ─── Entry point ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    game = Game()
    game.run()
