"""Seviye sonu surpriz aciklama videolari.

Bir seviyede surpriz kutu acildiysa, seviye biter bitmez o tarifin surpriz
urununu aciklayan kisa video oynatilir:
    - sefin SEVDIGI (arti puanli) urun  -> '<tarif>-iyi.mp4'
    - sefin SEVMEDIGI (eksi puanli) urun -> '<tarif>-kotu.mp4'
Video bitince (ya da oyuncu bir tusa basip atlayinca) bir sonraki ekrana gecilir.

Video oynatma ISTEGE BAGLIDIR: ffpyplayer kurulu degilse ya da dosya
bulunamazsa video sessizce atlanir ve oyun akisi bozulmaz. Boylece pygbag/web
yapisi ve eksik kurulumlar guvenle calismaya devam eder.
"""

import os

import pygame

from .settings import WIDTH, HEIGHT, BLACK, WHITE, get_font


# Videolarin aranacagi klasorler (ilk bulunan kullanilir): once proje icindeki
# 'sesler/', sonra masaustundeki 'sesler/'.
_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJECT = os.path.dirname(_HERE)
_SEARCH_DIRS = [
    os.path.join(_PROJECT, "sesler"),
    os.path.join(os.path.expanduser("~"), "Desktop", "sesler"),
]

# Tarif adi -> video dosya onadi (dosyalar '<onek>-iyi.mp4' / '<onek>-kotu.mp4').
VIDEO_PREFIX = {
    "Menemen":   "menemen",
    "Makarna":   "makarna",
    "Katmer":    "katmer",
    "Ali Nazik": "alinazik",
    "Beyran":    "beyran",
    "Şiveydiz":  "siveyediz",
}


def video_path_for(recipe_name, liked):
    """Tarif + (iyi/kotu) icin tam video yolunu dondurur; yoksa None.

    liked=True  -> '<onek>-iyi.mp4'  (sefin sevdigi, arti puanli urun)
    liked=False -> '<onek>-kotu.mp4' (sefin sevmedigi, eksi puanli urun)
    """
    prefix = VIDEO_PREFIX.get(recipe_name)
    if not prefix:
        return None
    fname = f"{prefix}-{'iyi' if liked else 'kotu'}.mp4"
    for d in _SEARCH_DIRS:
        path = os.path.join(d, fname)
        if os.path.exists(path):
            return path
    return None


class SurpriseVideoState:
    """Tek bir surpriz aciklama videosunu oynatip ardindan sonraki ekrana gecer.

    on_done: video bitince (ya da atlaninca) olusturulacak sonraki state'in
    fabrika fonksiyonu (genelde puanlama/Sonuc ekrani).
    """

    # Video bitince son kareyi bu kadar sure NET (kararmadan) gosterip oyle
    # gecis perdesini baslatiriz; boylece videonun sonu siyah perdeyle kaplanmaz.
    END_HOLD = 0.6

    def __init__(self, game, path, on_done):
        self.game = game
        self.t = 0.0
        self.path = path
        self.on_done = on_done
        self._player = None
        self._started = False     # MediaPlayer olusturuldu mu
        self._done = False        # sonraki ekrana gecis tetiklendi mi
        self._ended = False       # oynatma bitti, son kare tutuluyor
        self._hold_t = 0.0        # son kareyi tutma sayaci
        self._frame_surf = None   # en son cizilebilir kare (pygame Surface)
        self._scaled = None       # ekrana sigdirilmis olcekli kare (onbellek)
        self._last_pts = 0.0      # son cizilen karenin zaman damgasi (sn)
        self._duration = None     # video suresi (yedek bitis icin)
        self._wait = 0.0          # sonraki kareye kadar beklenecek sure (ffpyplayer val)
        self._shown_t = 0.0       # ilk kareden beri gecen sure (giris animasyonu)

    # --- yasam dongusu ---
    def _begin(self):
        """MediaPlayer'i gec (lazy) baslatir. Basarisizsa videoyu atlar."""
        self._started = True
        # video kendi sesini calacak -> arka plan muzigini gecici sustur
        try:
            from . import audio
            audio.pause_music()
        except Exception:
            pass
        try:
            from ffpyplayer.player import MediaPlayer
        except Exception:
            self._finish()
            return
        try:
            # paused=False: ses+goruntu hemen baslar. Sadece cozme amaciyla
            # kullaniyoruz; pencereyi pygame ciziyor.
            # autorotate=False: bazi videolarda (or. alinazik-iyi) hatali 90°
            # dondurme metadata'si var; bu, dogru YATAY goruntuyu dikey/yamuk
            # gosteriyor. Otomatik dondurmeyi kapatinca hepsi duzgun yatay olur
            # (dondurme bayragi olmayan diger videolar etkilenmez).
            self._player = MediaPlayer(self.path, ff_opts={"autorotate": False})
        except Exception:
            self._finish()

    def _close_player(self):
        if self._player is not None:
            try:
                self._player.close_player()
            except Exception:
                pass
            self._player = None

    def _end_playback(self):
        """Video sona erdi: oynaticiyi kapat, son kareyi kisa sure tutmaya gec."""
        if self._ended or self._done:
            return
        self._ended = True
        self._hold_t = 0.0
        self._close_player()

    def _finish(self):
        """Son kareyi tutma bitince (ya da atlaninca) sonraki ekrana gecer."""
        if self._done:
            return
        self._done = True
        self._close_player()
        try:
            from . import audio
            audio.resume_music()         # arka plan muzigini geri ac
        except Exception:
            pass
        self.game.change(self.on_done)

    def _to_surface(self, img):
        """ffpyplayer rgb24 karesini pygame yuzeyine cevirir."""
        w, h = img.get_size()
        buf = bytes(img.to_bytearray()[0])
        return pygame.image.frombuffer(buf, (w, h), "RGB").convert()

    # --- state arayuzu ---
    def handle_event(self, event):
        # Herhangi bir tus / fare tiklamasi videoyu atlar.
        if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self._finish()

    def update(self, dt):
        self.t += dt
        if self._frame_surf is not None:
            self._shown_t += dt          # giris animasyonu icin: ilk kareden beri
        if self._done:
            return
        # Oynatma bitti: son kareyi kisa sure NET goster, sonra gecisi baslat.
        if self._ended:
            self._hold_t += dt
            if self._hold_t >= self.END_HOLD:
                self._finish()
            return
        # Videoyu hemen baslat: goruntu, gecis perdesiyle birlikte 'pop' (buyuyerek
        # belirme) animasyonuyla gelir -> daha dikkat cekici, akici giris.
        if not self._started:
            self._begin()
        if self._player is None:
            return
        # ffpyplayer'in onerdigi zamanlama: get_frame, 'val' olarak SONRAKI kareye
        # kadar beklenmesi gereken sureyi dondurur. Bu sureyi dikkate almazsak
        # (her render karesinde bir video karesi cekersek) video gercek zamanin
        # katlari hizinda akar ve ses devam ederken goruntu erken donar. Bu yuzden
        # 'val' kadar bekleyip kareleri NATIF hizinda (ses saatiyle senkron) ilerletiriz.
        self._wait -= dt
        if self._wait > 0:
            return
        frame, val = self._player.get_frame()
        if val == "eof":
            self._end_playback()
            return
        if frame is not None:
            img, pts = frame
            self._frame_surf = self._to_surface(img)
            self._scaled = None       # yeni kare -> olcegi yeniden hesapla
            self._last_pts = pts
            if self._duration is None:
                d = self._player.get_metadata().get("duration")
                if d:
                    self._duration = d
        # 'val' sayisalsa sonraki kareye kadar bekle; degilse (kare hazir degil)
        # bir sonraki update'te tekrar dene.
        self._wait = val if isinstance(val, (int, float)) and val > 0 else 0.0

    def draw(self, surface):
        surface.fill(BLACK)
        if self._frame_surf is not None:
            sw, sh = self._frame_surf.get_size()
            base = min(WIDTH / sw, HEIGHT / sh)
            # GIRIS animasyonu (dikkat cekici): kare buyuyerek (pop) ve belirerek
            # gelir; etrafinda kisa altin hale parlar. ~0.5 sn sonra tam yerine oturur.
            e = min(1.0, self._shown_t / 0.5)
            ec = 1 - (1 - e) ** 3                       # ease-out-cubic (tasma yok)
            scale = base * (0.82 + 0.18 * ec)
            tw, th = max(1, int(sw * scale)), max(1, int(sh * scale))
            if e < 1.0:
                # altin hale (kare henuz kucukken etrafinda gorunur)
                halo = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                hr = pygame.Rect(0, 0, int(tw * 1.22), int(th * 1.22))
                hr.center = (WIDTH // 2, HEIGHT // 2)
                pygame.draw.ellipse(halo, (255, 200, 110, int(95 * (1 - e))), hr)
                surface.blit(halo, (0, 0))
            if e >= 1.0:
                if self._scaled is None:
                    self._scaled = pygame.transform.smoothscale(self._frame_surf, (tw, th))
                img = self._scaled
            else:
                img = pygame.transform.smoothscale(self._frame_surf, (tw, th))
                self._scaled = None
                img.set_alpha(int(255 * min(1.0, self._shown_t / 0.35)))
            surface.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
        else:
            draw = get_font(34, True).render("Sürpriz açıklaması yükleniyor...",
                                             True, WHITE)
            surface.blit(draw, draw.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        # Atlama ipucu (alt-orta, hafif golge serit uzerinde)
        hint = get_font(24, True).render("Atlamak için bir tuşa bas", True, WHITE)
        hr = hint.get_rect(center=(WIDTH // 2, HEIGHT - 34))
        bg = hr.inflate(28, 14)
        strip = pygame.Surface(bg.size, pygame.SRCALPHA)
        strip.fill((0, 0, 0, 150))
        surface.blit(strip, bg.topleft)
        surface.blit(hint, hr)
