# EYE — Modüler Saha İstihbaratı ve Video Analitik Sistemi

Sabit kameradan gelen görüntüyü tespit → takip → yapılandırılmış olay kaydına
dönüştürür ve bir web dashboard'unda canlı olarak gösterir.

> **Durum: Aşama 3 — takip ekranda çalışıyor.** Video dosyası `FileSource`
> üzerinden okunuyor, YOLO11n ile tespit ediliyor, BoT-SORT ile kalıcı track ID
> atanıyor ve kutular `#id sınıf güven` etiketiyle ekrana çiziliyor.
> Olay motoru, SQLite kaydı ve API henüz yazılmadı.
>
> Ölçülen işlem hızı: **17.5 FPS @ 1080p, CPU** (498 kare / 28.5 sn,
> `data/sample.mp4`), ReID kapalıyken. DESIGN §3'teki ≥15 FPS hedefi tutuyor.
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

# Video kaynağını tespit + track ID ile ekranda oynat — çıkmak için 'q'
# Pencere yeniden boyutlandırılabilir; sağ üstte kare no / işlem FPS /
# tespit ve track sayısı. Kutu rengi track ID'ye bağlı: renk değişirse ID değişmiştir.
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

- **GPU:** `torch` şu an CPU sürümü (`2.13.0+cpu`, `torch.cuda.is_available()`
  False). RTX 2060 üzerinde CUDA kullanmak için PyTorch'un CUDA wheel'i ayrıca
  kurulmalı; sonrasında `config.yaml` içinde `detection.device: "cuda"` ve
  `tracking.with_reid: true` yeterli.
- **Dashboard:** Node.js henüz kurulu değil. Kurulduktan sonra:
  `cd dashboard && npm install && npm run dev`
- **Docker:** `docker-compose.yml` iki servisi tanımlıyor ama Dockerfile'lar
  yazılmadı; `docker compose up` henüz çalışmaz.
