"""Mutfak alani, oyuncu ve pisirme mekanikleri.

Her oyuncunun kendi Kitchen ornegi vardir: malzeme kutulari, ocak + tencere
ve servis masasi. Grafikler tamamen pygame.draw ile uretildigi icin pygbag
icin harici gorsel dosyasi gerekmez.
"""

import math
import os
import random
import pygame

from .settings import (
    WIDTH, HEIGHT, WHITE, BLACK, GREY, LIGHT_GREY, WOOD, WOOD_DARK,
    TILE_A, TILE_B, RED, ORANGE, YELLOW, GREEN, get_font, SERVE_SCORE,
    PEEK_MAX, PEEK_DURATION, PEEK_PENALTY_1, PEEK_PENALTY_2,
    WRONG_INGREDIENT_PENALTY, QTY_WRONG_PENALTY,
    SURPRISE_LIKE, SURPRISE_DISLIKE,
)
from .recipes import INGREDIENTS, RECIPES, SURPRISE_PAIRS
from . import audio


# ----------------------------------------------------------------------------
# Sef karakter sprite'lari (assets/chefs.png erkek, chefs_female.png kadin)
# 2x2 atlas: satir 0 = kirmizi takim, satir 1 = mavi takim; sutun 0 = on,
# sutun 1 = yan (saga bakar). Yan poz sola bakacaginda yatay cevrilir.
# ----------------------------------------------------------------------------
CHEF_HEIGHT = 94          # oyun icinde karakterin yaklasik yuksekligi (px)
_CHEF_ATLAS = {}          # character -> [[front, side], [front, side]]
_CHEF_SCALED = {}         # (character, team, pose, flip, height) -> Surface


def _load_chef_sprites(character="male"):
    """2x2 atlasi okur, hucreleri saydam kenardan kirpip dondurur."""
    if character in _CHEF_ATLAS:
        return _CHEF_ATLAS[character]
    filename = "chefs_female.png" if character == "female" else "chefs.png"
    path = os.path.join(os.path.dirname(__file__), "..", "assets", filename)
    try:
        atlas = pygame.image.load(path).convert_alpha()
        cw, ch = atlas.get_width() // 2, atlas.get_height() // 2
        rows = []
        for row in range(2):
            cells = []
            for col in range(2):
                cell = atlas.subsurface((col * cw, row * ch, cw, ch)).copy()
                b = cell.get_bounding_rect(min_alpha=8)
                b.inflate_ip(14, 14)
                b.clamp_ip(cell.get_rect())
                cells.append(cell.subsurface(b).copy())
            rows.append(cells)
        _CHEF_ATLAS[character] = rows
    except Exception:
        _CHEF_ATLAS[character] = None
    return _CHEF_ATLAS[character]


def get_chef_sprite(character, team, pose, flip, height):
    """Olceklenmis (ve gerekirse cevrilmis) sef sprite'ini onbellekten dondurur."""
    key = (character, team, pose, bool(flip), int(height))
    if key in _CHEF_SCALED:
        return _CHEF_SCALED[key]
    atlas = _load_chef_sprites(character)
    spr = None
    if atlas:
        src = atlas[team][pose]
        w = max(1, int(src.get_width() * height / src.get_height()))
        spr = pygame.transform.smoothscale(src, (w, int(height)))
        if flip:
            spr = pygame.transform.flip(spr, True, False)
    _CHEF_SCALED[key] = spr
    return spr


def draw_chef_preview(surface, team, character, center, height=180):
    """Secim ekraninda on poz onizlemesi cizer (ayaklar 'center'da)."""
    spr = get_chef_sprite(character, team, 0, False, height)
    if spr is not None:
        surface.blit(spr, spr.get_rect(midbottom=center))


def market_title(name):
    """Oyuncu adina gore market basligi uretir: 'Zeynep'in Marketi' gibi.

    Turkce iyelik (genitive) ekini ses uyumuna gore otomatik secer; iki oyuncu
    icin de adlarina gore calisir.
    """
    name = (name or "Oyuncu").strip()
    vmap = {'a': 'ı', 'ı': 'ı', 'o': 'u', 'u': 'u',
            'e': 'i', 'i': 'i', 'ö': 'ü', 'ü': 'ü'}
    low = name.lower()
    last = None
    for ch in reversed(low):
        if ch in vmap:
            last = ch
            break
    v = vmap.get(last, 'i')
    ends_vowel = low[-1] in vmap if low else False
    suffix = ("n" if ends_vowel else "") + v + "n"
    return f"{name}'{suffix} Marketi"


# ----------------------------------------------------------------------------
# Malzeme / nesne cizim yardimcilari
# ----------------------------------------------------------------------------
# Surpriz kutu urunleri (markete/tarife karismaz; kendi katalogu): (renk, sekil)
SURPRISE_ITEMS = {
    "Mozzarella":         ((245, 245, 232), "blob"),
    "Zeytin":             ((86, 104, 52), "blob"),
    "Parmesan":           ((236, 222, 150), "grain"),
    "Pesto Sos":          ((92, 150, 72), "blob"),
    "Çikolata":           ((92, 56, 36), "blob"),
    "Ceviz":              ((172, 132, 92), "blob"),
    "Patates Kızartması": ((240, 200, 92), "grain"),
    "Ketçap":             ((200, 52, 46), "blob"),
    "Yoğurt":             ((245, 245, 240), "blob"),
    "Kuyruk Yağı":        ((236, 226, 200), "blob"),
    "Nohut":              ((212, 182, 122), "blob"),
    "Brokoli":            ((64, 140, 72), "blob"),
}


def draw_surprise_item(surface, name, cx, cy, s=12):
    """Surpriz kutu urununun ikonu (kendi katalogundan)."""
    col, shape = SURPRISE_ITEMS.get(name, ((200, 200, 200), "blob"))
    _draw_shape(surface, col, shape, cx, cy, s)


def draw_ingredient(surface, name, cx, cy, s=18):
    """Tek bir malzeme ikonu cizer (tipine gore sekil)."""
    ing = INGREDIENTS[name]
    _draw_shape(surface, ing.color, ing.shape, cx, cy, s)


def _draw_shape(surface, col, shape, cx, cy, s=18):
    """Renk + sekil tipine gore yiyecek ikonu cizer (ortak cizim)."""
    if shape == "drop":
        pygame.draw.circle(surface, col, (cx, cy + s // 4), s)
        pygame.draw.polygon(surface, col, [(cx - s + 2, cy), (cx + s - 2, cy), (cx, cy - s)])
    elif shape == "noodle":
        for i in range(-1, 2):
            pygame.draw.arc(surface, col, (cx - s + i * 3, cy - s, s * 2, s * 2),
                            0.4, math.pi - 0.4, 4)
        pygame.draw.circle(surface, tuple(max(0, c - 30) for c in col), (cx, cy), s, 3)
    elif shape == "grain":
        for dx, dy in [(-6, -4), (5, -6), (-3, 6), (7, 4), (0, 0)]:
            pygame.draw.rect(surface, col, (cx + dx, cy + dy, 6, 6), border_radius=2)
    elif shape == "blob":
        pygame.draw.circle(surface, col, (cx, cy), s)
        pygame.draw.circle(surface, tuple(min(255, c + 30) for c in col), (cx - 4, cy - 4), s // 3)
    elif shape == "leaf":
        pygame.draw.ellipse(surface, col, (cx - s, cy - s // 2, s * 2, s))
    elif shape == "egg":
        pygame.draw.circle(surface, col, (cx, cy), s)
    else:
        pygame.draw.circle(surface, col, (cx, cy), s)


# ----------------------------------------------------------------------------
# Tarif kagidi cizimi (hem acilis karti hem de oyun ici "Tarife Bak" kullanir)
# ----------------------------------------------------------------------------
CARD_W, CARD_H = 680, 640   # tarif kagidi olcusu (cok malzemeli tarifler de sigsin)

# Malzeme kutusu etkilesim yaricapi. Orta-alt kutu ile ocak arasi mesafe ~70px
# oldugu icin bu degeri ondan KUCUK tutuyoruz; boylece ocak ve kutu bolgeleri
# cakismaz (kutuda dururken ocak bosaltma, ocakta dururken kutu acilmaz).
BIN_RADIUS = 60


def _wrap_text(text, font, max_w):
    """Bir metni verilen genislige sigacak sekilde satirlara boler."""
    words = text.split(" ")
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if font.size(trial)[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_font(text, max_w, start_size, min_size=12, bold=False):
    """Metni max_w genisligine sigdiran en buyuk fontu dondurur."""
    size = start_size
    while size > min_size and get_font(size, bold).size(text)[0] > max_w:
        size -= 1
    return get_font(size, bold)


def _qty_spec(base_unit):
    """Bir malzemenin olcu birimini ve miktar seceneklerini dondurur.

    - tane/adet urunler -> 'adet',          secenekler 1, 2, 3
    - sivi urunler      -> 'su bardağı',     secenekler 0.5, 1.0, 1.5, 2.0
    - toz urunler       -> 'tatlı kaşığı',   secenekler 0.5, 1.0, 1.5, 2.0
    """
    if base_unit == "adet":
        return "adet", [1, 2, 3]
    if base_unit in ("su bardağı", "çay bardağı"):
        return "su bardağı", [0.5, 1.0, 1.5, 2.0]
    # cay kasigi vb. toz olcuLeri -> tatli kasigi
    return "tatlı kaşığı", [0.5, 1.0, 1.5, 2.0]


def _fmt_qty(amount, unit):
    """Miktari okunakli yazar: adet tam sayi, digerleri '0,5' / '1,0' bicimi."""
    if unit == "adet":
        return str(int(amount))
    return f"{amount:.1f}".replace(".", ",")


def make_recipe_surface(recipe, countdown=None):
    """Tarif kagidini tek bir yuzeye cizer ve dondurur.

    Malzeme ve adim sayisina gore satir araligi/font otomatik ayarlanir; boylece
    az veya cok malzemeli tum tarifler okunakli sekilde sigar. Ayni gorsel hem
    acilis kartinda hem de oyun ici "Tarife Bak" ekraninda kullanilir.
    """
    surf = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
    rect = surf.get_rect()

    # kagit zemin + cerceve
    pygame.draw.rect(surf, (252, 248, 235), rect, border_radius=20)
    pygame.draw.rect(surf, (190, 180, 150), rect, 6, border_radius=20)
    pygame.draw.rect(surf, (236, 226, 200), (0, 0, CARD_W, 14),
                     border_top_left_radius=20, border_top_right_radius=20)

    # baslik
    ti = get_font(42, True).render("TARİF", True, (180, 90, 50))
    surf.blit(ti, ti.get_rect(center=(CARD_W // 2, 46)))
    ni = get_font(58, True).render(recipe.name, True, (40, 40, 50))
    surf.blit(ni, ni.get_rect(center=(CARD_W // 2, 104)))
    pygame.draw.line(surf, (205, 195, 165), (40, 146), (CARD_W - 40, 146), 3)

    top = 166                 # liste baslik y'si
    list_top = top + 40       # ilk satir y'si
    list_bottom = CARD_H - 104
    avail = list_bottom - list_top

    # --- Malzemeler (miktar + olcu birimi ile), kart ortasinda ---
    # Yapilis/hazirlanis adimlari bilerek gosterilmez; sadece malzeme listesi.
    mh = get_font(30, True).render("Malzemeler", True, (150, 80, 50))
    surf.blit(mh, mh.get_rect(center=(CARD_W // 2, top + mh.get_height() // 2)))
    items = recipe.ingredients
    step_n = max(1, len(items))
    g = min(54, avail / step_n)                 # satir araligi
    ing_fs = int(max(16, min(27, g - 8)))       # taban font boyutu
    content_w = 460                             # ortalanmis liste genisligi
    left = (CARD_W - content_w) // 2
    block_h = step_n * g
    start_y = list_top + max(0, (avail - block_h) / 2)   # listeyi dikey ortala
    for i, nm in enumerate(items):
        y = int(start_y + i * g)
        if i % 2 == 0:
            pygame.draw.rect(surf, (244, 238, 220), (left, y, content_w, int(g) - 2),
                             border_radius=8)
        cy = y + int(g) // 2
        draw_ingredient(surf, nm, left + 30, cy, min(13, int(g / 3)))
        line = f"{recipe.amount_text(nm)} {recipe.display_name(nm)}"
        f = _fit_font(line, content_w - 90, ing_fs, 13, bold=True)
        img = f.render(line, True, (45, 45, 55))
        surf.blit(img, (left + 60, cy - img.get_height() // 2))

    # --- Alt bilgi serisi: pisirme sicakligi ve suresi ---
    bar = pygame.Rect(40, CARD_H - 92, CARD_W - 80, 42)
    pygame.draw.rect(surf, (250, 235, 215), bar, border_radius=10)
    pygame.draw.rect(surf, (210, 150, 110), bar, 2, border_radius=10)
    info = f"Pişirme: {recipe.temperature}°C    •    Süre: {recipe.cook_time:.0f} sn"
    ii = get_font(25, True).render(info, True, (170, 80, 50))
    surf.blit(ii, ii.get_rect(center=(bar.centerx, bar.centery)))

    if countdown is not None:
        ci = get_font(21, True).render(f"{countdown} sn sonra kapanıyor...",
                                       True, (130, 130, 140))
        surf.blit(ci, ci.get_rect(center=(CARD_W // 2, CARD_H - 28)))

    return surf


# ----------------------------------------------------------------------------
# Oyuncu
# ----------------------------------------------------------------------------
def _shade(color, f):
    """Rengi koyulastirir (f<1) veya aydinlatir (f>1)."""
    if f <= 1:
        return tuple(int(c * f) for c in color)
    return tuple(min(255, int(c + (255 - c) * (f - 1))) for c in color)


class Player:
    """Yarismaci sef karakteri (top-down 3/4 gorunum, insansi).

    Mavi tema = erkek, kirmizi tema = kadin. Yon (on/arka/yan) yuz ve sac ile
    ayirt edilir; tum cizim pygame.draw ile uretilir (harici gorsel gerekmez).
    """

    def __init__(self, name, x, y, color, controls, gender="male", team_index=0):
        self.name = name or "Oyuncu"
        self.x = x
        self.y = y
        self.color = color
        self.gender = gender          # "male" / "female" (sprite dosyasini secer)
        self.team_index = team_index  # 0 = kirmizi takim, 1 = mavi takim (atlas satiri)
        self.controls = controls   # {"up","down","left","right","interact"}
        # Hareket hizi (iki oyuncu icin de ayni). Etkilesim mesafeleri/carpisma
        # konuma bagli oldugundan gorsel tasarim degisse de aynen calisir.
        self.speed = 290
        self.radius = 26
        self.bob = 0.0
        self.moving = False
        self.basket = []           # toplanan malzemeler
        self.has_dish = False
        self.facing = 1            # yatay yon (-1 sol / +1 sag)
        self.facing4 = "down"      # 4 yon: down/up/left/right (top-down)
        self.block_timer = 0.0     # tava ile bloke kalan sure (2. seviye)
        self.carrying_pan = False  # elinde tava tasiyor mu
        # 3. seviye kaygan zemin (yag) savrulmasi
        self.want = (0.0, 0.0)     # gitmek istedigi yon (savrulma yonu icin)
        self.slip_timer = 0.0
        self.slip_vx = 0.0
        self.slip_vy = 0.0
        self.surprise_held = None  # surpriz kutudan alinan urun (elde)

    @property
    def pos(self):
        return (int(self.x), int(self.y))

    def update(self, dt, keys, bounds):
        c = self.controls
        dx = (keys[c["right"]] - keys[c["left"]])
        dy = (keys[c["down"]] - keys[c["up"]])
        self.moving = bool(dx or dy)
        if dx:
            self.facing = 1 if dx > 0 else -1
        # yonu belirle (yatay baskinsa yan, degilse on/arka)
        if dx and abs(dx) >= abs(dy):
            self.facing4 = "right" if dx > 0 else "left"
        elif dy:
            self.facing4 = "down" if dy > 0 else "up"
        if dx and dy:
            inv = 0.7071
            dx *= inv
            dy *= inv
        self.want = (dx, dy)
        if self.slip_timer > 0:
            # Kaygan zemin: savrulma hizi baskin, input zayif (kontrol zor - madde 19)
            self.slip_timer = max(0.0, self.slip_timer - dt)
            self.x += self.slip_vx * dt + dx * self.speed * 0.30 * dt
            self.y += self.slip_vy * dt + dy * self.speed * 0.30 * dt
            self.slip_vx *= 0.95
            self.slip_vy *= 0.95
            self.moving = True
        else:
            self.x += dx * self.speed * dt
            self.y += dy * self.speed * dt
        # mutfak sinirlari icinde tut
        self.x = max(bounds.left + self.radius, min(bounds.right - self.radius, self.x))
        self.y = max(bounds.top + self.radius, min(bounds.bottom - self.radius, self.y))
        self.bob += dt * (10 if self.moving else 4)

    def start_slip(self):
        """Yag dokuntusune basinca gitmek istedigi yonun TERSINE savrulur (2 sn)."""
        if self.slip_timer > 0:
            return False
        wx, wy = self.want
        if wx == 0 and wy == 0:
            wx, wy = {"down": (0, 1), "up": (0, -1),
                      "left": (-1, 0), "right": (1, 0)}[self.facing4]
        mag = math.hypot(wx, wy) or 1.0
        sp = 330
        px, py = -wy / mag, wx / mag                  # yana savrulma (zorluk)
        side = 1 if (int(self.bob * 7) % 2 == 0) else -1
        self.slip_vx = (-wx / mag) * sp + px * 90 * side
        self.slip_vy = (-wy / mag) * sp + py * 90 * side
        self.slip_timer = 2.0                          # savrulma 2 saniye (madde 18)
        return True

    # --- renk paleti ---
    def _palette(self):
        a = self.color
        return {
            "accent": a,
            "accent_d": _shade(a, 0.72),
            "accent_l": _shade(a, 1.25),
            "jacket": (245, 243, 236),
            "jacket_sh": (214, 212, 203),
            "skin": (236, 198, 165),
            "skin_sh": (212, 170, 138),
            "hair": (62, 44, 32) if self.gender == "male" else (108, 60, 42),
            "pants": (62, 64, 74),
            "shoe": (242, 242, 247),
        }

    def _sprite(self):
        """Bakis yonune gore uygun sef sprite'ini dondurur (yoksa None)."""
        character = self.gender if self.gender in ("male", "female") else "male"
        d = self.facing4
        if d == "left":
            return get_chef_sprite(character, self.team_index, 1, True, CHEF_HEIGHT)
        if d == "right":
            return get_chef_sprite(character, self.team_index, 1, False, CHEF_HEIGHT)
        return get_chef_sprite(character, self.team_index, 0, False, CHEF_HEIGHT)

    def draw(self, surface):
        cx, cy = self.pos
        bob = math.sin(self.bob) * (3 if self.moving else 1.2)

        # zemin golgesi
        sh = pygame.Surface((52, 20), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0, 0, 0, 70), sh.get_rect())
        surface.blit(sh, (cx - 26, cy + 16))

        spr = self._sprite()
        if spr is not None:
            # Gercek sef gorseli: ayaklar oyuncu konumunun altinda
            rect = spr.get_rect(midbottom=(cx, int(cy + 30 + bob)))
            surface.blit(spr, rect)
            head_top = rect.top - 6
        else:
            # Yedek: prosedurel karakter (gorsel yuklenemezse)
            cy_b = int(cy + bob)
            swing = math.sin(self.bob) * (4 if self.moving else 0)
            pal = self._palette()
            self._draw_legs(surface, cx, cy_b, swing, pal)
            self._draw_body(surface, cx, cy_b, swing, pal)
            self._draw_head(surface, cx, cy_b, pal)
            head_top = cy_b - 52        # tasinan ogeler/etiketler icin referans
        # tasinan malzemeler (sepet ogeleri: (ad, miktar))
        if self.basket:
            bx = cx - (len(self.basket) - 1) * 11
            for i, (nm, _amt) in enumerate(self.basket):
                draw_ingredient(surface, nm, bx + i * 22, head_top, 9)
        # tasinan yemek tabagi
        if self.has_dish:
            pygame.draw.ellipse(surface, WHITE, (cx - 18, head_top - 6, 36, 18))
            pygame.draw.ellipse(surface, (235, 200, 120), (cx - 12, head_top - 4, 24, 12))

        # elde tutulan surpriz urun (altin halka icinde, dikkat cekici)
        if self.surprise_held is not None:
            sx, sy = cx + 22, head_top - 2
            ga = 90 + int(math.sin(self.bob) * 60)
            gl = pygame.Surface((34, 34), pygame.SRCALPHA)
            pygame.draw.circle(gl, (255, 225, 120, max(40, ga)), (17, 17), 16)
            surface.blit(gl, (sx - 17, sy - 17))
            pygame.draw.circle(surface, (250, 246, 235), (sx, sy), 12)
            pygame.draw.circle(surface, (235, 195, 90), (sx, sy), 12, 2)
            draw_surprise_item(surface, self.surprise_held, sx, sy, 8)

        # isim etiketi
        img = get_font(22, True).render(self.name, True, WHITE)
        bgr = img.get_rect(center=(cx, cy + 38))
        bg = bgr.inflate(12, 6)
        s2 = pygame.Surface(bg.size, pygame.SRCALPHA)
        s2.fill((0, 0, 0, 140))
        surface.blit(s2, bg)
        surface.blit(img, bgr)

        # bloke gostergesi (tava ile vurulunca): donen yildizlar + 'Bloke!'
        if self.block_timer > 0:
            for i in range(3):
                ang = self.bob * 5 + i * (math.tau / 3)
                sx = int(cx + math.cos(ang) * 24)
                sy = int(head_top - 4 + math.sin(ang) * 5)
                pygame.draw.circle(surface, (255, 215, 70), (sx, sy), 4)
            bi = get_font(20, True).render("Bloke!", True, (255, 210, 80))
            br = bi.get_rect(center=(cx, head_top - 20))
            bgp = br.inflate(12, 6)
            sb = pygame.Surface(bgp.size, pygame.SRCALPHA)
            sb.fill((0, 0, 0, 150))
            surface.blit(sb, bgp)
            surface.blit(bi, br)

    # ------------------------------------------------------------------
    # Karakter parcalari
    # ------------------------------------------------------------------
    def _draw_legs(self, surface, cx, cy_b, swing, pal):
        """Rahat pantolon + spor ayakkabi (yuruyusle hafif salinim)."""
        s = int(swing)
        for side, off in ((-1, s), (1, -s)):
            hx = cx + side * 7
            fx = cx + side * 8
            fy = cy_b + 24 + off
            pygame.draw.line(surface, pal["pants"], (hx, cy_b + 12), (fx, fy), 9)
            # spor ayakkabi
            pygame.draw.ellipse(surface, pal["shoe"], (fx - 8, fy - 3, 18, 11))
            pygame.draw.ellipse(surface, pal["accent"], (fx - 8, fy + 3, 18, 5))
            pygame.draw.ellipse(surface, pal["jacket_sh"], (fx - 8, fy - 3, 18, 11), 1)

    def _draw_body(self, surface, cx, cy_b, swing, pal):
        """Modern sef ceketi + onluk (yon farkina gore on/arka)."""
        d = self.facing4
        s = int(swing)
        # --- kollar (cepheye gore) ---
        for side, off in ((-1, -s), (1, s)):
            sx = cx + side * 15
            hx = cx + side * 17
            hy = cy_b + 12 + off
            pygame.draw.line(surface, pal["jacket"], (sx, cy_b - 6), (hx, hy), 10)
            pygame.draw.line(surface, pal["accent"], (hx - side, hy - 3), (hx + side, hy + 4), 6)  # manset
            pygame.draw.circle(surface, pal["skin"], (hx, hy + 3), 4)   # el

        # --- govde (ceket) ---
        torso = pygame.Rect(cx - 18, cy_b - 12, 36, 30)
        pygame.draw.rect(surface, pal["jacket"], torso, border_radius=11)
        pygame.draw.rect(surface, pal["jacket_sh"], torso, 2, border_radius=11)
        # omuz golgesi
        pygame.draw.ellipse(surface, pal["jacket_sh"], (cx - 18, cy_b - 13, 36, 10))

        if d == "up":
            # ARKA: onluk yok; capraz onluk ipleri + yaka
            pygame.draw.line(surface, pal["accent_d"], (cx - 10, cy_b - 8), (cx + 10, cy_b + 12), 3)
            pygame.draw.line(surface, pal["accent_d"], (cx + 10, cy_b - 8), (cx - 10, cy_b + 12), 3)
            pygame.draw.rect(surface, pal["accent"], (cx - 11, cy_b - 13, 22, 5), border_radius=3)
        else:
            # ON/YAN: onluk (aksan rengi) + cift sira dugme
            apron = pygame.Rect(cx - 13, cy_b - 6, 26, 24)
            pygame.draw.rect(surface, pal["accent"], apron, border_radius=8)
            pygame.draw.rect(surface, pal["accent_d"], apron, 2, border_radius=8)
            pygame.draw.line(surface, pal["accent_d"], (cx - 9, cy_b - 6), (cx - 6, cy_b - 12), 2)  # askilar
            pygame.draw.line(surface, pal["accent_d"], (cx + 9, cy_b - 6), (cx + 6, cy_b - 12), 2)
            # yaka (V)
            pygame.draw.line(surface, pal["accent"], (cx - 8, cy_b - 12), (cx, cy_b - 4), 3)
            pygame.draw.line(surface, pal["accent"], (cx + 8, cy_b - 12), (cx, cy_b - 4), 3)
            # cep
            pygame.draw.rect(surface, pal["accent_d"], (cx - 6, cy_b + 6, 12, 8), 2, border_radius=2)

    def _draw_head(self, surface, cx, cy_b, pal):
        """Bas: cilt + sac (cinsiyet/yone gore) + yuz + sef sapkasi."""
        d = self.facing4
        hy = cy_b - 24
        hr = 13
        female = self.gender == "female"
        hair = pal["hair"]

        # kadin: arka sac (at kuyrugu) bas arkasinda kalir
        if female and d != "down":
            if d == "up":
                pygame.draw.ellipse(surface, hair, (cx - 7, hy + 2, 14, 26))
                pygame.draw.circle(surface, _shade(hair, 1.12), (cx, hy + 24), 4)
            else:
                back = -1 if d == "right" else 1   # arka, yonun tersi
                pygame.draw.ellipse(surface, hair, (cx + back * 6 - 6, hy - 2, 13, 24))

        # boyun + bas
        pygame.draw.line(surface, pal["skin_sh"], (cx, hy + hr - 2), (cx, hy + hr + 4), 8)
        pygame.draw.circle(surface, pal["skin"], (cx, hy), hr)
        pygame.draw.circle(surface, pal["skin_sh"], (cx, hy), hr, 1)

        if d == "down":
            self._draw_face_front(surface, cx, hy, hr, pal, female)
        elif d == "up":
            self._draw_hair_back(surface, cx, hy, hr, hair, female)
        else:  # yan profil
            self._draw_face_side(surface, cx, hy, hr, pal, hair, female,
                                 1 if d == "right" else -1)

        self._draw_toque(surface, cx, hy - hr + 2, pal)

    def _draw_face_front(self, surface, cx, hy, hr, pal, female):
        hair = pal["hair"]
        # sac: alin cizgisi (erkek kisa kep / kadin ortadan ayrik)
        pygame.draw.circle(surface, hair, (cx, hy - 3), hr, 0)
        pygame.draw.circle(surface, pal["skin"], (cx, hy + 2), hr - 1)
        if female:
            pygame.draw.line(surface, _shade(hair, 0.9), (cx, hy - hr + 2), (cx, hy - 4), 2)
            pygame.draw.ellipse(surface, hair, (cx - hr - 1, hy - 6, 6, 16))   # yan sac
            pygame.draw.ellipse(surface, hair, (cx + hr - 5, hy - 6, 6, 16))
        else:
            pygame.draw.rect(surface, hair, (cx - hr + 1, hy - hr + 1, 2 * hr - 2, 6),
                             border_radius=3)
        # kaslar (enerjik/rekabetci - hafif iceri egik)
        pygame.draw.line(surface, _shade(hair, 0.8), (cx - 8, hy - 1), (cx - 3, hy - 2), 2)
        pygame.draw.line(surface, _shade(hair, 0.8), (cx + 3, hy - 2), (cx + 8, hy - 1), 2)
        # gozler
        for ex in (-5, 5):
            pygame.draw.circle(surface, (250, 250, 252), (cx + ex, hy + 3), 3)
            pygame.draw.circle(surface, (45, 35, 30), (cx + ex + 1, hy + 3), 2)
            pygame.draw.circle(surface, (255, 255, 255), (cx + ex + 2, hy + 2), 1)
        # burun + guleryuz
        pygame.draw.line(surface, pal["skin_sh"], (cx, hy + 4), (cx, hy + 6), 1)
        pygame.draw.arc(surface, (150, 70, 60), (cx - 5, hy + 5, 10, 7), math.pi, math.tau, 2)
        if female:   # dudak vurgusu (kirmizi temaya gonderme)
            pygame.draw.line(surface, (190, 90, 90), (cx - 3, hy + 9), (cx + 3, hy + 9), 2)

    def _draw_hair_back(self, surface, cx, hy, hr, hair, female):
        # arka kafa tamamen sac
        pygame.draw.circle(surface, hair, (cx, hy), hr)
        pygame.draw.circle(surface, _shade(hair, 1.12), (cx, hy - 3), hr - 4)
        if not female:
            pygame.draw.line(surface, _shade(hair, 0.8), (cx - 6, hy + hr - 2),
                             (cx + 6, hy + hr - 2), 2)  # ense

    def _draw_face_side(self, surface, cx, hy, hr, pal, hair, female, dr):
        # sac: arka tarafi kapla
        pygame.draw.circle(surface, hair, (cx - dr * 3, hy - 2), hr)
        pygame.draw.circle(surface, pal["skin"], (cx + dr * 3, hy + 1), hr - 2)
        # burun (on kenar)
        pygame.draw.circle(surface, pal["skin_sh"], (cx + dr * (hr - 1), hy + 3), 2)
        # tek goz
        pygame.draw.circle(surface, (250, 250, 252), (cx + dr * 5, hy + 2), 3)
        pygame.draw.circle(surface, (45, 35, 30), (cx + dr * 6, hy + 2), 2)
        # kas
        pygame.draw.line(surface, _shade(hair, 0.8), (cx + dr * 2, hy - 2),
                         (cx + dr * 8, hy - 1), 2)
        # gulumseme
        pygame.draw.line(surface, (150, 70, 60), (cx + dr * 4, hy + 7), (cx + dr * 8, hy + 6), 2)

    def _draw_toque(self, surface, cx, top_y, pal):
        """Modern sef sapkasi (beyaz) + ince aksan bandi."""
        band = pygame.Rect(cx - 15, top_y - 2, 30, 8)
        pygame.draw.rect(surface, pal["jacket"], band, border_radius=4)
        pygame.draw.rect(surface, pal["accent"], (cx - 15, top_y + 2, 30, 3))  # aksan band
        pygame.draw.circle(surface, pal["jacket"], (cx - 9, top_y - 6), 8)
        pygame.draw.circle(surface, pal["jacket"], (cx + 9, top_y - 6), 8)
        pygame.draw.circle(surface, pal["jacket"], (cx, top_y - 11), 10)
        pygame.draw.circle(surface, pal["jacket_sh"], (cx, top_y - 11), 10, 1)


# ----------------------------------------------------------------------------
# Mutfak
# ----------------------------------------------------------------------------
class Kitchen:
    """Tek bir oyuncunun mutfak alani ve tum etkilesim mantigi."""

    def __init__(self, rect, name, color, controls, accent, peek_label="X",
                 recipe=None, gender="male", team_index=0):
        self.gender = gender
        self.team_index = team_index
        self.area = rect                       # tum mutfak dikdortgeni
        self.interior = rect.inflate(-40, -40)  # bu mutfagin kendi sinirlari
        self.interior.top = rect.top + 20
        # Oyuncu hareket siniri. Varsayilan kendi mutfagidir; GameState ortak
        # harita icin bunu tum ekrana genisletir (oyuncular her yere gidebilir).
        self.move_bounds = self.interior
        self.color = color
        self.accent = accent
        self.score = 0
        self.served = []                       # servis edilen tariflerin adlari
        # Juri sefi puanlama metrikleri (seviye boyunca toplanir)
        self.m_wrong = 0          # yanlis urun sayisi
        self.m_excess = 0         # ayni dogru urunun fazla/tekrar kullanimi
        self.m_added = 0          # tencereye eklenen toplam urun
        self.m_order_hits = 0     # dogru sirada eklenen malzeme adedi
        self.m_order_total = 0    # toplam beklenen malzeme adedi
        self.m_gram_hits = 0      # dogru miktarli malzeme (teslim edilen yemekte)
        self.m_gram_total = 0     # kontrol edilen toplam malzeme
        self.m_qty_wrong = 0      # eksik/fazla miktarli malzeme adedi
        self.pot_amounts = {}     # mevcut yemekte malzeme -> toplam eklenen miktar
        self.carried_qty_wrong = 0  # elde tasinan yemekteki hatali miktar sayisi
        # Bir kez servis yapinca bu seviye boyunca market kapanir (yeni seviyede
        # yeni Kitchen olusturuldugu icin kendiliginden tekrar acilir).
        self.market_locked = False
        self.m_overheat = 0.0     # hedef ustunde pisirme suresi (saniye)
        self.add_order = []       # mevcut yemekte ekleme sirasi
        self.anim_t = 0.0
        self.flash = 0.0                       # servis/feedback flash zamanlayici
        self.flash_text = ""

        # tarife bakma durumu (oyun ici)
        self.peek_label = peek_label           # tus etiketi ("X" / "Ü")
        self.peek_count = 0                    # kac defa bakildi
        self.peek_timer = 0.0                  # tarif ekranda kalma sayaci
        self.in_play = False                   # sadece oyun fazinda aktif
        self.peek_btn = pygame.Rect(0, 0, 196, 50)
        self.peek_btn.center = (rect.right - 110, rect.bottom - 38)

        # miktar secme kutucugu (None = kapali). Sadece bu oyuncuya aittir.
        # ornek: {"name": "Su", "amount": 1, "unit": "su bardağı"}
        self.qty = None

        # bu oyunun yemegi (sistem tarafindan secilir; varsayilan ilk tarif)
        self.recipe = recipe if recipe is not None else RECIPES[0]

        # ocak / tencere durumu
        self.pot_contents = set()
        self.temp = 20.0
        self.cook_progress = 0.0
        self.cooked = False
        self.cooking_now = False        # ocakta aktif pisirme (pisirme sesi icin)

        # yerlesim (mutfak yerel koordinatlari)
        kx = rect.x
        self.stove_pos = (kx + rect.width // 2, rect.top + 250)
        self.serve_pos = (kx + rect.width // 2, rect.bottom - 60)

        # malzeme deposu: tarifin malzemeleri KARISIK sirada dizilir; boylece
        # oyuncu kutulara bakarak tarif sirasini cikaramaz.
        self._build_bins()

        # oyuncu mutfak ortasinda
        px = kx + rect.width // 2
        py = rect.top + 370
        self.player = Player(name, px, py, color, controls,
                             gender=self.gender, team_index=self.team_index)

    def _build_bins(self):
        """Markete tarif malzemeleri + birkac EKSTRA urun koyar, KARISIK sirada.

        Markette her zaman tarif malzemesi sayisindan FAZLA secenek bulunur.
        Ekstra urunler katalogtan (hepsi gercek mutfak malzemesi) secilir; yani
        alakasiz degildir. Dogru malzemeler ozel isaret/renk ile belli edilmez.
        """
        a = self.area
        needed = list(self.recipe.ingredients)
        n = len(needed)
        # toplam kutu <=10 olacak sekilde en az 1 ekstra urun ekle
        extra_count = min(4, 10 - n)
        pool = [nm for nm in INGREDIENTS if nm not in needed]
        random.shuffle(pool)
        names = needed + pool[:extra_count]
        random.shuffle(names)                     # karisik sira (madde 6/7/10)
        total = len(names)
        cols = min(5, max(3, math.ceil(total / 2)))
        col_w = a.width / cols
        bw = int(min(96, col_w - 22))
        bh = int(min(66, bw * 0.74))
        # iki sira ust tezgaha; alt sira ocagin uzerine gelmeyecek kadar yukarida
        top = a.top + 58
        row_gap = 86
        self.bins = []
        for i, nm in enumerate(names):
            col = i % cols
            row = i // cols
            x = a.x + int(col_w * (col + 0.5))
            y = top + row * row_gap
            self.bins.append({"name": nm, "pos": (x, y), "w": bw, "h": bh})

    # --- yardimcilar ---
    def _near(self, pos, radius=78):
        px, py = self.player.pos
        return math.hypot(px - pos[0], py - pos[1]) <= radius

    @property
    def needed(self):
        return set(self.recipe.ingredients)

    @property
    def pot_full(self):
        return self.pot_contents == self.needed

    def _set_flash(self, text):
        self.flash = 1.2
        self.flash_text = text

    # --- tarife bakma ---
    def peek_available(self):
        """Henuz bakma hakki var mi? (2 hakkin ardindan buton da kalkar)"""
        return self.peek_count < PEEK_MAX

    def try_peek(self):
        """Oyuncu tarife bakmak istedi. Hak varsa tarifi acar ve puan duser."""
        if not self.in_play or not self.peek_available():
            return False
        self.peek_count += 1
        self.peek_timer = PEEK_DURATION
        penalty = PEEK_PENALTY_1 if self.peek_count == 1 else PEEK_PENALTY_2
        self.score -= penalty
        self._set_flash(f"Tarife bakıldı  (-{penalty})")
        return True

    # --- miktar secme ---
    def qty_adjust(self, delta):
        """Miktar kutucugu acikken secenekler arasinda gezinir."""
        if self.qty is None:
            return
        q = self.qty
        q["idx"] = max(0, min(len(q["options"]) - 1, q["idx"] + delta))

    def _confirm_qty(self):
        """Secilen miktar onaylanir; urun SECILEN MIKTARIYLA sepete eklenir.

        Miktar artik sepete/tencereye tasinir; uygunluk kontrolu yemek teslim
        edildiginde (gercek eklenen miktar uzerinden) yapilir.
        """
        q = self.qty
        self.qty = None
        nm = q["name"]
        amount = q["options"][q["idx"]]
        self.player.basket.append((nm, amount))
        audio.play("pickup")              # markette urun alma sesi (genel)
        self._set_flash(f"{_fmt_qty(amount, q['unit'])} {q['unit']} "
                        f"{INGREDIENTS[nm].name} alındı")

    # --- guncelleme ---
    def update(self, dt, keys):
        self.anim_t += dt
        self.cooking_now = False          # erken cikislarda pisirme sesi susar
        self.flash = max(0.0, self.flash - dt)
        if self.peek_timer > 0:
            self.peek_timer = max(0.0, self.peek_timer - dt)
        # Tava ile bloke: 3 sn boyunca hareket/pisirme/etkilesim yok (madde 13-14)
        if self.player.block_timer > 0:
            self.player.block_timer = max(0.0, self.player.block_timer - dt)
            return
        # miktar kutucugu acikken bu oyuncu beklemede (hareket/pisirme donmus)
        if self.qty is not None:
            return
        self.player.update(dt, keys, self.move_bounds)

        # ocak isisi: tencere dolu ve pisirme bitmediyse (tava tasirken pisirilemez)
        heating = (keys[self.player.controls["interact"]]
                   and self.pot_full and not self.cooked
                   and self._near(self.stove_pos, 90)
                   and not self.player.carrying_pan)
        self.cooking_now = bool(heating)      # pisirme sesi icin (GameState okur)
        if self.pot_full and not self.cooked:
            if heating:
                self.temp = min(200.0, self.temp + 130 * dt)
            else:
                self.temp = max(20.0, self.temp - 70 * dt)
            lo, hi = self.recipe.temp_band
            if lo <= self.temp <= hi:
                self.cook_progress += dt
                if self.cook_progress >= self.recipe.cook_time:
                    self.cooked = True
                    self._set_flash("Pisti! Tabagi al")
            elif self.temp > hi:
                # hedefin uzerinde pisirme (pisme derecesi puanini etkiler)
                self.m_overheat += dt
        else:
            self.temp = max(20.0, self.temp - 40 * dt)

    def interact(self):
        """Etkilesim tusuna basildiginda cagrilir (tek seferlik)."""
        p = self.player

        # 0) Miktar kutucugu acuksa, etkilesim tusu MIKTARI ONAYLAR
        if self.qty is not None:
            self._confirm_qty()
            return

        # 1) Pisen yemegi al
        if self.cooked and not p.has_dish and self._near(self.stove_pos, 95):
            self._record_order()                          # ekleme sirasi puani
            self.carried_qty_wrong = self._record_quantities()  # miktar uygunlugu
            p.has_dish = True
            self._reset_pot()
            self._set_flash("Tabak alindi")
            return

        # 2) Servis masasina birak
        if p.has_dish and self._near(self.serve_pos, 95):
            p.has_dish = False
            self.score += SERVE_SCORE
            self.served.append(self.recipe)
            # Miktar cezasi artik EKLEME aninda (ocakta) uygulanir; serviste degil.
            self._set_flash(f"+{SERVE_SCORE} Servis!")
            self.carried_qty_wrong = 0
            # Elde surpriz urun varsa yemege eklenmis sayilir -> sefin ozel puani.
            # (Normal puanlamayi/sirayi/gramaji/yanlis-malzemeyi etkilemez.)
            if p.surprise_held is not None:
                self._use_surprise(p)
            # Servis sonrasi bu seviye boyunca market kapanir (madde 2/6).
            self.market_locked = True
            self._next_recipe()
            return

        # 3) Malzeme kutusuna etkilesim -> HER ZAMAN MIKTAR SECME kutucugu acilir
        #    (madde 11-13: hicbir urun miktar sectirmeden otomatik alinmaz).
        #    Ayni urun tekrar tekrar alinabilir (madde 1-3); engel yoktur.
        #    Oyuncu hangi malzemeyi kullanacagini dusunerek secer; dogru olan
        #    ozel isaretle belli edilmez.
        for b in self.bins:
            if self._near(b["pos"], BIN_RADIUS):
                nm = b["name"]
                if self.market_locked:
                    # Servis yapan oyuncu bu seviyede artik urun alamaz (madde 5)
                    self._set_flash("Servis yapıldı, market kapalı")
                elif len(p.basket) >= 4:
                    self._set_flash("Sepet dolu")
                else:
                    unit, opts = _qty_spec(self.recipe.unit_of(nm))
                    idx = opts.index(1.0) if 1.0 in opts else 0   # varsayilan 1
                    self.qty = {"name": nm, "unit": unit,
                                "options": opts, "idx": idx}
                return

        # 4) Sepetteki malzemeleri tencereye bosalt
        #    Dogru malzemeler tencereye girer; YANLIS malzeme de eklenebilir
        #    ama eklendigi an oyuncudan puan duser.
        if (self._near(self.stove_pos, 95) and not self.cooked
                and (p.basket or p.surprise_held is not None)):
            had_basket = bool(p.basket)
            wrong = 0       # yanlis urun (tarifte yok)
            excess = 0      # ayni dogru urunu tekrar ekleme (fazla)
            q_eksik = 0     # eksik MIKTARDA eklenen malzeme
            q_fazla = 0     # fazla MIKTARDA eklenen malzeme
            for nm, amt in list(p.basket):
                self.m_added += 1
                if nm in self.needed:
                    if nm not in self.pot_contents:
                        self.pot_contents.add(nm)
                        self.add_order.append(nm)   # ekleme sirasini kaydet
                        self.pot_amounts[nm] = amt
                        # MIKTAR kontrolu: eksik/fazla eklenirse aninda ceza
                        req = self.recipe.amount_of(nm)
                        if amt < req - 1e-6:
                            q_eksik += 1
                        elif amt > req + 1e-6:
                            q_fazla += 1
                    else:
                        self.pot_amounts[nm] = self.pot_amounts.get(nm, 0) + amt
                        excess += 1   # ayni dogru malzeme tekrar -> fazla kullanim
                else:
                    wrong += 1
            self.m_wrong += wrong
            self.m_excess += excess
            p.basket = []
            # yanlis/fazla urun + eksik/fazla MIKTAR -> aninda puan kirimi
            penalty = ((wrong + excess) * WRONG_INGREDIENT_PENALTY
                       + (q_eksik + q_fazla) * QTY_WRONG_PENALTY)
            if penalty:
                self.score -= penalty
                audio.play("wrong")       # yanlis/eksik-fazla miktar sesi
                labels = []
                if wrong:
                    labels.append("yanlış ürün")
                if q_eksik:
                    labels.append("eksik miktar")
                if q_fazla or excess:
                    labels.append("fazla miktar")
                self._set_flash(f"{', '.join(labels).capitalize()}! (-{penalty})")
            elif had_basket and p.surprise_held is None:
                audio.play("correct")     # tencereye dogru urun(ler) eklendi
                self._set_flash("Tencereye eklendi")
            # Elde surpriz urun varsa YEMEGE EKLENIR -> sefin ozel puani
            # (normal puanlama/sira/gramaj/yanlis-malzeme etkilenmez). Bu, sürprizi
            # ocakta yemege koyma aksiyonudur.
            if p.surprise_held is not None:
                self._use_surprise(p)
            return

    def _record_order(self):
        """Mevcut yemekteki ekleme sirasinin tarif sirasina uygunlugunu olcer."""
        order = self.add_order
        if not order:
            return
        canon = list(self.recipe.ingredients)
        hits = sum(1 for i, nm in enumerate(order)
                   if i < len(canon) and canon[i] == nm)
        self.m_order_hits += hits
        self.m_order_total += len(canon)

    def _record_quantities(self):
        """Tencerede biriken GERCEK miktarlari tarif miktarlariyla karsilastirir.

        Her malzeme icin eklenen toplam miktar tarifte yazandan eksik VEYA fazla
        ise hatali sayilir. Hatali malzeme adedini dondurur (servis cezasi icin).
        """
        qty_wrong = 0
        for nm in self.recipe.ingredients:
            required = self.recipe.amount_of(nm)
            actual = self.pot_amounts.get(nm, 0)
            self.m_gram_total += 1
            if abs(actual - required) < 1e-6:
                self.m_gram_hits += 1
            else:
                qty_wrong += 1        # eksik veya fazla
        self.m_qty_wrong += qty_wrong
        return qty_wrong

    def _reset_pot(self):
        self.pot_contents = set()
        self.pot_amounts = {}
        self.temp = 20.0
        self.cook_progress = 0.0
        self.cooked = False
        self.add_order = []

    def _use_surprise(self, p):
        """Elde tutulan surpriz urun yemege eklenir; sefin ozel puani uygulanir.

        Sefin sevdigi urun -> +SURPRISE_LIKE, sevmedigi -> -SURPRISE_DISLIKE.
        Bu puan normal tarif puanlamasina EK olarak skora yansir; tarif sirasi,
        gramaj, yanlis-malzeme ve pisirme metrikleri ETKILENMEZ.
        """
        item = p.surprise_held
        p.surprise_held = None
        pair = SURPRISE_PAIRS.get(self.recipe.name)
        if not pair or item is None:
            return
        liked, disliked = pair
        if item == liked:
            self.score += SURPRISE_LIKE
            self._set_flash(f"Şefin favorisi: {item}! (+{SURPRISE_LIKE})")
        elif item == disliked:
            self.score -= SURPRISE_DISLIKE
            self._set_flash(f"Şef sevmedi: {item} (-{SURPRISE_DISLIKE})")

    def _next_recipe(self):
        # Yemek tum oyun boyunca aynidir (sistem oyun basinda secer); servis
        # sonrasi oyuncu ayni yemegi tekrar yapabilir. Sadece sepet temizlenir.
        self.player.basket = []

    def end_penalty(self):
        """Sure bitiminde elinde/tencerede yemek varsa ceza miktarini dondurur."""
        from .settings import UNSERVED_PENALTY
        pending = 0
        if self.player.has_dish:
            pending += 1
        if self.pot_contents:
            pending += 1
        return pending * UNSERVED_PENALTY

    # --- cizim ---
    def draw(self, surface):
        # Tek cagri ile tam cizim (bagimsiz/test kullanimi icin).
        self.draw_world(surface)
        self.draw_actor(surface)

    def draw_world(self, surface):
        """Zemin, market, ocak, servis ve skor/gosterge (oyuncularin ALTI)."""
        self._draw_floor(surface)
        self._draw_counters(surface)
        for b in self.bins:
            self._draw_bin(surface, b)
        self._draw_serving(surface)
        self._draw_stove(surface)
        self._draw_hud(surface)
        if self.in_play:
            self._draw_peek_button(surface)

    def draw_actor(self, surface):
        """Oyuncu ve ona bagli UI (oyuncularin USTU).

        Ortak haritada oyuncu diger oyuncunun alanina girince arkada kalmasin
        diye, tum mutfaklarin 'world' katmani cizildikten SONRA cizilir.
        """
        self.player.draw(surface)
        self._draw_prompts(surface)
        self._draw_flash(surface)
        if self.qty is not None:
            self._draw_qty_box(surface)
        if self.in_play and self.peek_timer > 0:
            self._draw_peek_overlay(surface)

    def _draw_qty_box(self, surface):
        """Etkilesim yapan oyuncunun yaninda acilan kisiye ozel miktar kutucugu."""
        q = self.qty
        bw, bh = 250, 138
        # oyuncunun ustunde konumlandir, mutfak alani icine sigdir
        cx = max(self.area.left + bw // 2 + 8,
                 min(self.area.right - bw // 2 - 8, int(self.player.x)))
        cy = max(self.area.top + bh // 2 + 8, int(self.player.y) - 120)
        rect = pygame.Rect(0, 0, bw, bh)
        rect.center = (cx, cy)

        # golge + kagit zemin (tema ile uyumlu krem)
        sh = pygame.Surface((bw, bh + 6), pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 90), (0, 6, bw, bh), border_radius=14)
        surface.blit(sh, (rect.x, rect.y))
        pygame.draw.rect(surface, (250, 246, 236), rect, border_radius=14)
        pygame.draw.rect(surface, self.accent, rect, 4, border_radius=14)
        # konusma balonu sivri ucu (oyuncuya isaret)
        pygame.draw.polygon(surface, (250, 246, 236),
                            [(cx - 12, rect.bottom - 2), (cx + 12, rect.bottom - 2),
                             (cx, rect.bottom + 14)])

        # baslik: malzeme adi + ikon
        draw_ingredient(surface, q["name"], rect.x + 28, rect.y + 26, 12)
        nm = get_font(26, True).render(INGREDIENTS[q["name"]].name, True, (45, 45, 55))
        surface.blit(nm, (rect.x + 50, rect.y + 12))

        # miktar satiri:  ◀   N birim   ▶
        midy = rect.y + 70
        pygame.draw.polygon(surface, self.accent,
                            [(rect.x + 22, midy), (rect.x + 40, midy - 12),
                             (rect.x + 40, midy + 12)])
        pygame.draw.polygon(surface, self.accent,
                            [(rect.right - 22, midy), (rect.right - 40, midy - 12),
                             (rect.right - 40, midy + 12)])
        amount = q["options"][q["idx"]]
        amt = get_font(40, True).render(_fmt_qty(amount, q["unit"]), True, (40, 40, 50))
        surface.blit(amt, amt.get_rect(center=(cx, midy)))
        unit = get_font(20, True).render(q["unit"], True, (120, 90, 70))
        surface.blit(unit, unit.get_rect(center=(cx, midy + 26)))

        # alt ipucu: hareket tuslari miktari degistirir, etkilesim onaylar
        key_name = {pygame.K_e: "E", pygame.K_RSHIFT: "Shift"}.get(
            self.player.controls["interact"], "")
        hint = get_font(17, True).render(f"− / +  ile seç    [{key_name}] Onayla",
                                         True, (110, 110, 120))
        surface.blit(hint, hint.get_rect(center=(cx, rect.bottom - 16)))

    def _draw_peek_button(self, surface):
        """Oyuncunun kendi kosesindeki 'Tarife Bak' butonu.

        2 hak da kullanilinca buton gizlenir (madde 18).
        """
        if not self.peek_available():
            return
        r = self.peek_btn
        # golge + zemin
        pygame.draw.rect(surface, (0, 0, 0, 90), r.move(0, 4), border_radius=12)
        pygame.draw.rect(surface, self.accent, r, border_radius=12)
        pygame.draw.rect(surface, tuple(max(0, c - 50) for c in self.accent),
                         r, 3, border_radius=12)
        t = get_font(24, True).render(f"Tarife Bak  [{self.peek_label}]", True, WHITE)
        surface.blit(t, t.get_rect(center=(r.centerx, r.centery - 8)))
        remaining = PEEK_MAX - self.peek_count
        sub = get_font(18, True).render(f"Kalan hak: {remaining}", True, (240, 240, 245))
        surface.blit(sub, sub.get_rect(center=(r.centerx, r.centery + 14)))

    def _draw_peek_overlay(self, surface):
        """Tarife bakildiginda oyuncunun KENDI tarafinda tarifi gosterir."""
        a = self.area
        # sadece bu oyuncunun yarisini karart
        dim = pygame.Surface((a.width, a.height), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        surface.blit(dim, a.topleft)

        countdown = int(math.ceil(self.peek_timer))
        sheet = make_recipe_surface(self.recipe, countdown=countdown)
        # oyuncunun yarisina sigacak sekilde olcekle
        max_w, max_h = a.width - 50, a.height - 90
        scale = min(max_w / CARD_W, max_h / CARD_H)
        sw, sh = int(CARD_W * scale), int(CARD_H * scale)
        scaled = pygame.transform.smoothscale(sheet, (sw, sh))
        rect = scaled.get_rect(center=a.center)
        # hafif salinim (tema ile uyumlu)
        rect.y += int(math.sin(self.anim_t * 2) * 3)
        surface.blit(scaled, rect)

    def _draw_floor(self, surface):
        a = self.area
        tile = 64
        for ty in range(a.top, a.bottom, tile):
            for tx in range(a.left, a.right, tile):
                c = TILE_A if ((tx // tile + ty // tile) % 2 == 0) else TILE_B
                pygame.draw.rect(surface, c, (tx, ty, tile, tile))
        # Cerceve: ORTA CIZGI olmadan (ortak harita). Yalnizca dis kenarlar +
        # ust/alt cizgiler cizilir; iki alanin birlestigi merkez kenari bos kalir.
        col = tuple(max(0, x - 30) for x in self.accent)
        pygame.draw.line(surface, col, (a.left, a.top + 3), (a.right, a.top + 3), 6)
        pygame.draw.line(surface, col, (a.left, a.bottom - 3), (a.right, a.bottom - 3), 6)
        if a.left <= 0:
            pygame.draw.line(surface, col, (a.left + 3, a.top), (a.left + 3, a.bottom), 6)
        if a.right >= WIDTH:
            pygame.draw.line(surface, col, (a.right - 3, a.top), (a.right - 3, a.bottom), 6)

    def _draw_counters(self, surface):
        # ust tezgah (mutfak masasi) - kutu siralari uzerine otursun diye genis
        top = pygame.Rect(self.area.x + 20, self.area.top + 34, self.area.width - 40, 196)
        pygame.draw.rect(surface, WOOD, top, border_radius=10)
        pygame.draw.rect(surface, WOOD_DARK, top, 4, border_radius=10)
        # market basligi: "<Ad>'in Marketi" - market alaninin ustunde, ortalanmis,
        # buyuk ve belirgin (beyaz degil; oyuncu vurgu rengi + golge ile okunakli).
        title = market_title(self.player.name)
        f = get_font(32, True)
        cx, cy = self.area.centerx, self.area.top + 19
        rect = f.render(title, True, self.accent).get_rect(center=(cx, cy))
        surface.blit(f.render(title, True, (25, 25, 32)), rect.move(2, 2))  # golge
        surface.blit(f.render(title, True, self.accent), rect)

    def _draw_bin(self, surface, b):
        bx, by = b["pos"]
        w = b.get("w", 88)
        h = b.get("h", 72)
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (bx, by)
        near = self._near(b["pos"], BIN_RADIUS)
        col = (210, 215, 225) if not near else (235, 240, 250)
        pygame.draw.rect(surface, col, rect, border_radius=10)
        pygame.draw.rect(surface, GREY, rect, 3, border_radius=10)
        # bol miktarda malzeme yigini (kutu boyutuna gore olcekli)
        s = max(7, int(w * 0.12))
        ox, oy = int(w * 0.26), int(h * 0.12)
        for dx, dy in [(-ox, oy), (0, oy + 2), (ox, oy), (-ox // 2, -oy - 2), (ox // 2, -oy - 2)]:
            draw_ingredient(surface, b["name"], bx + dx, by + dy, s)
        # etiket (kutu altinda, kutuya sigacak fontla)
        f = _fit_font(b["name"], w + 44, 18, 11, bold=True)
        label = f.render(b["name"], True, BLACK)
        surface.blit(label, label.get_rect(center=(bx, rect.bottom + 12)))
        # Not: dogru malzemeler hicbir ayirt edici simge (yesil yuvarlak vb.) ile
        # belli edilmez; oyuncu dogru olani yalnizca tarife bakarak secer.

    def _draw_stove(self, surface):
        sx, sy = self.stove_pos
        # ocak govdesi
        body = pygame.Rect(sx - 80, sy - 50, 160, 110)
        pygame.draw.rect(surface, (70, 74, 86), body, border_radius=12)
        pygame.draw.rect(surface, (40, 43, 52), body, 4, border_radius=12)
        # ocak gozu
        pygame.draw.circle(surface, (30, 32, 40), (sx, sy + 4), 46)
        # alev animasyonu (pisirirken)
        active = self.pot_full and not self.cooked and self.temp > 40
        if active:
            for i in range(8):
                ang = i / 8 * math.tau
                flick = 10 + 8 * abs(math.sin(self.anim_t * 9 + i))
                fx = sx + math.cos(ang) * 30
                fy = sy + 4 + math.sin(ang) * 30
                pygame.draw.circle(surface, ORANGE, (int(fx), int(fy)), int(flick * 0.5))
                pygame.draw.circle(surface, YELLOW, (int(fx), int(fy)), int(flick * 0.3))

        # tencere
        pot = pygame.Rect(sx - 50, sy - 30, 100, 62)
        pygame.draw.ellipse(surface, (90, 95, 105), pot)
        pygame.draw.ellipse(surface, (60, 64, 74), pot, 4)
        pygame.draw.rect(surface, (60, 64, 74), (sx - 64, sy - 18, 14, 8), border_radius=3)
        pygame.draw.rect(surface, (60, 64, 74), (sx + 50, sy - 18, 14, 8), border_radius=3)
        # icindekiler
        if self.pot_contents:
            col = self.recipe.dish_color
            inner = pygame.Rect(sx - 42, sy - 22, 84, 30)
            pygame.draw.ellipse(surface, col, inner)
            for j, nm in enumerate(sorted(self.pot_contents)):
                draw_ingredient(surface, nm, sx - 30 + j * 20, sy - 8, 8)
        # buhar (pisirirken)
        if active or self.cooked:
            for i in range(3):
                off = (self.anim_t * 30 + i * 18) % 54
                alpha = max(0, 160 - int(off * 3))
                s = pygame.Surface((20, 20), pygame.SRCALPHA)
                pygame.draw.circle(s, (255, 255, 255, alpha), (10, 10),
                                   6 + i, 0)
                surface.blit(s, (sx - 10 + (i - 1) * 14, sy - 40 - off))
        # pisme halkasi
        if self.pot_full and not self.cooked:
            frac = min(1.0, self.cook_progress / self.recipe.cook_time)
            rect = pygame.Rect(sx - 40, sy - 70, 80, 80)
            pygame.draw.arc(surface, (60, 60, 70), rect, 0, math.tau, 5)
            pygame.draw.arc(surface, GREEN, rect, -math.pi / 2,
                            -math.pi / 2 + frac * math.tau, 6)
        if self.cooked:
            pygame.draw.circle(surface, GREEN, (sx, sy - 56), 14)
            tick = get_font(26, True).render("OK", True, WHITE)
            surface.blit(tick, tick.get_rect(center=(sx, sy - 56)))

    def _draw_serving(self, surface):
        sx, sy = self.serve_pos
        table = pygame.Rect(sx - 110, sy - 28, 220, 60)
        pygame.draw.rect(surface, WOOD_DARK, table, border_radius=12)
        pygame.draw.rect(surface, BLACK, table, 3, border_radius=12)
        pygame.draw.ellipse(surface, WHITE, (sx - 34, sy - 16, 68, 34))
        pygame.draw.ellipse(surface, LIGHT_GREY, (sx - 34, sy - 16, 68, 34), 3)
        lbl = get_font(20, True).render("SERVIS", True, WHITE)
        surface.blit(lbl, lbl.get_rect(center=(sx, sy - 40)))

    def _draw_prompts(self, surface):
        """Yakindaki etkilesim icin ipucu balonu."""
        p = self.player
        # miktar kutucugu acikken normal ipucu gosterilmez
        if self.qty is not None:
            return
        hint = None
        # sira interact() ile ayni: once ocak/servis durumlari, sonra kutular,
        # en son ocak bosaltma/pisirme (kutu-ocak cakismasini onlemek icin).
        if self.cooked and not p.has_dish and self._near(self.stove_pos, 95):
            hint = "Tabagi Al"
        elif p.has_dish and self._near(self.serve_pos, 95):
            hint = "Servis Et"
        else:
            # tum kutular icin ayni ipucu; dogru/yanlis ayrimi yapilmaz.
            # Her etkilesim miktar kutucugu acar (ayni urun tekrar alinabilir).
            # Servis yapan oyuncu icin market kapali oldugundan ipucu gosterilmez.
            if not self.market_locked:
                for b in self.bins:
                    if self._near(b["pos"], BIN_RADIUS):
                        hint = "Topla"
                        break
            if hint is None:
                if (p.surprise_held is not None and not self.cooked
                        and self._near(self.stove_pos, 95)):
                    hint = "Sürprizi Yemeğe Koy"   # ocakta surprizi ekle
                elif self.pot_full and not self.cooked and self._near(self.stove_pos, 95):
                    hint = "Pisir (BASILI TUT)"
                elif self._near(self.stove_pos, 95) and p.basket:
                    hint = "Tencereye Koy"
        if hint:
            key_name = {pygame.K_e: "E", pygame.K_RSHIFT: "SHIFT"}.get(
                p.controls["interact"], "")
            txt = f"[{key_name}] {hint}"
            img = get_font(22, True).render(txt, True, BLACK)
            r = img.get_rect(center=(p.x, p.y - 70))
            bg = r.inflate(16, 10)
            pygame.draw.rect(surface, YELLOW, bg, border_radius=8)
            pygame.draw.rect(surface, BLACK, bg, 2, border_radius=8)
            surface.blit(img, r)

    def _draw_hud(self, surface):
        """Bu oyuncunun skoru ve (pisirme sirasinda) sicaklik gostergesi.

        Tarif malzeme listesi artik buradan cizilmez; iki oyuncu icin TEK ortak
        liste GameState tarafindan merkeze cizilir.
        """
        # skor (sag ust)
        sc = get_font(30, True).render(f"{self.score}", True, WHITE)
        scr = sc.get_rect(topright=(self.area.right - 16, self.area.top + 6))
        bg = scr.inflate(24, 10)
        ss = pygame.Surface(bg.size, pygame.SRCALPHA)
        ss.fill((20, 22, 30, 200))
        surface.blit(ss, bg)
        pygame.draw.rect(surface, self.accent, bg, 2, border_radius=6)
        surface.blit(sc, scr)

        # sicaklik gostergesi (pisirme sirasinda)
        if self.pot_full and not self.cooked:
            self._draw_temp_gauge(surface)

    def _draw_temp_gauge(self, surface):
        gw, gh = 250, 26
        # Mutfagin DIS kenarina yerlesir; merkezdeki ortak tarif panelinin
        # arkasinda kalmasin diye (sol mutfak sol kenar, sag mutfak sag kenar).
        if self.area.centerx < WIDTH // 2:
            gx = self.area.left + 16
        else:
            gx = self.area.right - 16 - gw
        gy = self.area.bottom - 230
        bar = pygame.Rect(gx, gy, gw, gh)
        pygame.draw.rect(surface, (40, 42, 52), bar, border_radius=6)
        lo, hi = self.recipe.temp_band
        # yesil hedef bant
        bx = gx + int(lo / 200 * gw)
        bw = int((hi - lo) / 200 * gw)
        pygame.draw.rect(surface, (50, 140, 70), (bx, gy, bw, gh), border_radius=4)
        # ibre
        nx = gx + int(min(200, self.temp) / 200 * gw)
        pygame.draw.rect(surface, RED, (nx - 3, gy - 4, 6, gh + 8), border_radius=3)
        t = get_font(20, True).render(
            f"{int(self.temp)}C / hedef {self.recipe.temperature}C", True, WHITE)
        surface.blit(t, (gx, gy - 24))

    def _draw_flash(self, surface):
        if self.flash <= 0:
            return
        alpha = int(255 * min(1.0, self.flash / 0.4))
        img = get_font(30, True).render(self.flash_text, True, WHITE)
        r = img.get_rect(center=(self.area.centerx, self.area.top + 220))
        bg = r.inflate(24, 14)
        s = pygame.Surface(bg.size, pygame.SRCALPHA)
        s.fill((30, 30, 40, min(220, alpha)))
        surface.blit(s, bg)
        img.set_alpha(alpha)
        surface.blit(img, r)
