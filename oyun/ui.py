"""UI bilesenleri: buton, metin girisi, gecis (transition) animasyonu ve cizim yardimcilari."""

import math
import pygame

from .settings import (
    WIDTH, HEIGHT, WHITE, BLACK, DARK, GREY, LIGHT_GREY, get_font,
)
from . import audio


def draw_text(surface, text, size, x, y, color=WHITE, center=True, bold=False):
    """Yardimci metin cizimi. Konumu dondurur."""
    font = get_font(size, bold)
    img = font.render(text, True, color)
    rect = img.get_rect()
    if center:
        rect.center = (x, y)
    else:
        rect.topleft = (x, y)
    surface.blit(img, rect)
    return rect


def draw_round_rect(surface, rect, color, radius=12, width=0):
    pygame.draw.rect(surface, color, rect, width, border_radius=radius)


class Button:
    """Animasyonlu, hover efektli buton."""

    def __init__(self, text, center, size=(280, 70), base_color=(235, 110, 90),
                 font_size=36):
        self.text = text
        self.rect = pygame.Rect(0, 0, *size)
        self.rect.center = center
        self.base_color = base_color
        self.font_size = font_size
        self.hover = False
        self._t = 0.0
        self.enabled = True

    def update(self, dt, mouse_pos):
        self.hover = self.enabled and self.rect.collidepoint(mouse_pos)
        self._t += dt

    def handle_event(self, event):
        """Tikla -> True dondurur."""
        if not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                audio.play("button")
                return True
        return False

    def draw(self, surface):
        # Hover'da hafif buyume ve parlama
        scale = 1.0 + (0.04 * math.sin(self._t * 6)) if self.hover else 1.0
        w = int(self.rect.width * scale)
        h = int(self.rect.height * scale)
        r = pygame.Rect(0, 0, w, h)
        r.center = self.rect.center

        col = self.base_color
        if not self.enabled:
            col = GREY
        elif self.hover:
            col = tuple(min(255, c + 30) for c in self.base_color)

        # golge
        shadow = r.move(0, 6)
        draw_round_rect(surface, shadow, (0, 0, 0, 80), radius=16)
        draw_round_rect(surface, r, col, radius=16)
        draw_round_rect(surface, r, tuple(max(0, c - 50) for c in col), radius=16, width=3)
        draw_text(surface, self.text, self.font_size, r.centerx, r.centery,
                  WHITE if self.enabled else LIGHT_GREY, bold=True)


class TextInput:
    """Tek satirli metin giris kutusu (oyuncu adi icin)."""

    def __init__(self, center, size=(420, 64), placeholder="", max_len=14,
                 accent=(235, 110, 90)):
        self.rect = pygame.Rect(0, 0, *size)
        self.rect.center = center
        self.text = ""
        self.placeholder = placeholder
        self.max_len = max_len
        self.active = False
        self.accent = accent
        self._caret = 0.0

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                self.active = False
            elif event.unicode and event.unicode.isprintable():
                if len(self.text) < self.max_len:
                    self.text += event.unicode

    def update(self, dt):
        self._caret += dt

    def draw(self, surface):
        bg = (255, 255, 255)
        draw_round_rect(surface, self.rect, bg, radius=12)
        border = self.accent if self.active else GREY
        draw_round_rect(surface, self.rect, border, radius=12, width=3)

        show = self.text if self.text else self.placeholder
        color = (40, 40, 50) if self.text else (160, 160, 170)
        img = get_font(34).render(show, True, color)
        surface.blit(img, (self.rect.x + 16, self.rect.centery - img.get_height() // 2))

        # imlec
        if self.active and int(self._caret * 2) % 2 == 0:
            tw = get_font(34).size(self.text)[0]
            cx = self.rect.x + 16 + tw + 2
            pygame.draw.line(surface, (40, 40, 50),
                             (cx, self.rect.y + 14), (cx, self.rect.bottom - 14), 2)


class Transition:
    """Ekranlar arasi siyah perde gecis animasyonu (fade out -> fade in)."""

    IDLE, OUT, IN = 0, 1, 2

    def __init__(self, duration=0.45):
        self.duration = duration
        self.state = self.IDLE
        self.t = 0.0
        self._callback = None
        self.surface = pygame.Surface((WIDTH, HEIGHT))
        self.surface.fill(BLACK)

    def start(self, callback):
        """Gecisi baslatir; perde kapaninca callback cagrilir."""
        if self.state != self.IDLE:
            return
        self.state = self.OUT
        self.t = 0.0
        self._callback = callback

    @property
    def busy(self):
        return self.state != self.IDLE

    def update(self, dt):
        if self.state == self.IDLE:
            return
        self.t += dt
        if self.state == self.OUT and self.t >= self.duration:
            # perde tamamen kapali -> ekrani degistir
            if self._callback:
                self._callback()
                self._callback = None
            self.state = self.IN
            self.t = 0.0
        elif self.state == self.IN and self.t >= self.duration:
            self.state = self.IDLE
            self.t = 0.0

    def draw(self, surface):
        if self.state == self.IDLE:
            return
        p = min(1.0, self.t / self.duration)
        if self.state == self.OUT:
            alpha = int(255 * p)
        else:  # IN
            alpha = int(255 * (1 - p))
        self.surface.set_alpha(alpha)
        surface.blit(self.surface, (0, 0))


def draw_vertical_gradient(surface, rect, top_color, bottom_color):
    """Dikey degrade arka plan cizer."""
    x, y, w, h = rect
    for i in range(h):
        ratio = i / max(1, h - 1)
        col = tuple(int(top_color[c] + (bottom_color[c] - top_color[c]) * ratio)
                    for c in range(3))
        pygame.draw.line(surface, col, (x, y + i), (x + w, y + i))
