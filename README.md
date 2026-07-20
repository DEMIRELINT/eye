# EYE — Modüler Saha İstihbaratı ve Video Analitik Sistemi

Sabit kameradan gelen görüntüyü tespit → takip → yapılandırılmış olay kaydına
dönüştürür ve bir web dashboard'unda canlı olarak gösterir.

> **Durum: Aşama 4 — olaylar kalıcı kaydediliyor.** Boru hattı uçtan uca
> çalışıyor: kaynak → tespit (YOLO11n) → takip (BoT-SORT) → olay üretimi →
> SQLite + kanıt karesi. API, WebSocket ve dashboard henüz yazılmadı.
>
> Örnek koşu (`data/sample.mp4`, 440 kare): **176 olay** üretildi
> (14 `object_entered`, 88 `track_lost`, 74 `track_recovered`),
> `data/eye.db`'ye 176 event + 14 track yazıldı, `frames/` altında 176 kanıt
> karesi birikti ve 176/176 SHA-256 hash'i dosyalarla eşleşti.
>
> Ölçülen işlem hızı: **15.1 FPS @ 1080p, CPU**. DESIGN §3'teki ≥15 FPS hedefi
> hâlâ tutuyor ama sınıra yaklaştı — fark kanıt karelerinin JPEG olarak
> yazılmasından geliyor.
>
> **ReID durumu:** Kod tarafı tamamen inşa edildi (`tracking.reid_model`
> ayarıyla gerçek görünüm vektörü çıkarılıyor), ancak CPU'da maliyeti
> 14.6 ms/kare — uçtan uca FPS 14.7'ye düşüyor, yani hedefin altına.
> Bu yüzden `config.yaml`'da varsayılan **kapalı**. GPU (CUDA wheel)
> kurulduktan sonra `tracking.with_reid: true` tek satırıyla açılır.

Tüm tasarım kararları ve gerekçeleri: [`docs/DESIGN.md`](docs/DESIGN.md)

## Kurulum: TODO

Şimdilik çalışan adımlar:

```bash
# Python bağımlılıkları
.venv/Scripts/pip install -e ".[dev]"

# Testler (hızlı olanlar; model indiren "slow" testler atlanır)
.venv/Scripts/pytest

# Gerçek modeli yükleyen smoke test — ilk çalıştırmada yolo11n.pt iner
.venv/Scripts/pytest -m slow

# Tüm boru hattını çalıştır (tespit + takip + olay + kayıt) — çıkmak için 'q'
# Pencere yeniden boyutlandırılabilir; sağ üstte kare no / işlem FPS /
# tespit, track ve olay sayısı. Kutu rengi track ID'ye bağlı: renk değişirse
# ID değişmiştir. Üretilen olaylar konsola Türkçe tek satır olarak akar.
# Kayıtlar data/eye.db'ye BİRİKİR (silinmez); kanıt kareleri frames/ altına düşer.
# Kaynak varsayılan olarak config.yaml'daki camera.source'tan gelir.
.venv/Scripts/python scripts/play_source.py

# Başka bir video denemek için:
.venv/Scripts/python scripts/play_source.py --source data/baska_video.mp4

# API (iskelet — endpoint gövdeleri henüz boş)
.venv/Scripts/uvicorn src.api.app:create_app --factory --reload
```

Ayarlar için `.env.example` dosyasını `.env` olarak kopyalayın. Varsayılanlar
`config.yaml` içindedir; `.env` bunları ezer.

### Açık TODO'lar

- **Örnek klip sabit kamera değil:** Şu anki `data/sample.mp4` hava (drone)
  çekimi ve kamera hareket ediyor. DESIGN §4 kamerayı sabit varsayıp
  `gmc_method: "none"` (hareket kompanzasyonu kapalı) seçmişti; hareketli
  kamerada bu, takip eşleştirmesini bozuyor ve `track_lost`/`track_recovered`
  olaylarını gereksiz çoğaltıyor (176 olayın 162'si bu iki tip).
  Sabit kameradan çekilmiş bir klip ile tekrar ölçülmeli. (İHA desteği v2
  kapsamındadır — DESIGN §2, kapsam kuralı.)
- **Eşik kalibrasyonu:** `detection.confidence_threshold: 0.5` gerçek veriyle
  kalibre edilmedi (DESIGN §9.3). Aralıklı tespitler track'leri
  lost↔active arasında gezdiriyor.
- **GPU:** `torch` şu an CPU sürümü (`2.13.0+cpu`, `torch.cuda.is_available()`
  False). RTX 2060 üzerinde CUDA kullanmak için PyTorch'un CUDA wheel'i ayrıca
  kurulmalı; sonrasında `config.yaml` içinde `detection.device: "cuda"` ve
  `tracking.with_reid: true` yeterli.
- **Dashboard:** Node.js henüz kurulu değil. Kurulduktan sonra:
  `cd dashboard && npm install && npm run dev`
- **Docker:** `docker-compose.yml` iki servisi tanımlıyor ama Dockerfile'lar
  yazılmadı; `docker compose up` henüz çalışmaz.
