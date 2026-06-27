# 🍝 Mutfak Yarışı

İki oyunculu, mutfak temalı bir yarış oyunu. **Python + Pygame** ile yazıldı ve
**pygbag** ile web tarayıcısında çalışacak şekilde hazırlandı. Tüm grafikler
kod içinde `pygame.draw` ile üretildiğinden harici görsel dosyası gerekmez —
bu sayede web paketi çok küçük kalır.

## 🎮 Nasıl Oynanır

1. **Karşılama ekranı** → "Oyuna Başla".
2. **İsim ekranı** → iki oyuncu adını yaz → "Başla".
3. **Tarif kâğıdı** ekranın ortasında açılır, 5 saniye gösterilir (ilk tarif: *Makarna*), sonra kendiliğinden kapanır.
4. **90 saniye** boyunca yemek hazırla ve servis et.
5. Süre bitince **Sonuç ekranı** (servis masası) → "Sıralama Ekranına Geç" → **Sıralama**.

### Kontroller
| | Sol oyuncu | Sağ oyuncu |
|---|---|---|
| Hareket | `W A S D` | `← ↑ → ↓` |
| Etkileşim | `E` | `Sağ Shift` |

### Oyun döngüsü
1. Malzeme kutularına yürü, `E`/`Shift` ile tarifte gereken malzemeleri **topla**.
2. **Ocağa** git, etkileşim tuşuyla malzemeleri **tencereye koy**.
3. Etkileşim tuşunu **basılı tutarak** ocağı ısıt. Sıcaklığı hedef bandın
   (yeşil bölge) içinde tut — sıcaklık çok yükselirse pişme durur. İlerleme
   halkası dolunca yemek **pişer**.
4. Pişen yemeği **al**, **servis masasına** götür ve servis et (`+10` puan).
5. Süre bitince elinde/tencerede kalan yemekler için **ceza** uygulanır (`-5`).

## 🖥️ Masaüstünde çalıştırma
```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install pygame                # veya: pip install pygame-ce
python main.py
```

## 🌐 Web (pygbag) build / çalıştırma
```bash
pip install pygbag
# Bu klasörün BİR ÜSTÜNDEN çalıştırın (klasör adıyla):
pygbag mutfak_oyunu               # http://localhost:8000 adresinde sunar
# Sadece statik dosyaları üretmek için:
pygbag --build mutfak_oyunu       # çıktı: mutfak_oyunu/build/web/
```
> ⚠️ Sanal ortam (`.venv`) klasörünü proje klasörünün **dışında** tutun;
> aksi halde pygbag onu da paketleyip build'i şişirir.

Üretilen `build/web/` klasörünü herhangi bir statik web sunucusuna
(GitHub Pages, Netlify, itch.io vb.) yükleyerek yayınlayabilirsiniz.

## 📁 Proje yapısı
```
mutfak_oyunu/
├── main.py              # Giriş noktası: asenkron ana döngü (pygbag uyumlu) + ekran yöneticisi
├── requirements.txt
└── oyun/
    ├── settings.py      # Sabitler, renkler, font yardımcıları
    ├── recipes.py       # Tarifler ve malzemeler (ilk tarif: Makarna)
    ├── ui.py            # Buton, metin girişi, geçiş animasyonu, çizim yardımcıları
    ├── kitchen.py       # Oyuncu + mutfak + ocak/tencere mekanikleri ve çizimi
    └── states.py        # Ekranlar: Karşılama, İsim, Oyun, Sonuç, Sıralama
```
