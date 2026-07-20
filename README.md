# EYE — Modüler Saha İstihbaratı ve Video Analitik Sistemi

Sabit kameradan gelen görüntüyü tespit → takip → yapılandırılmış olay kaydına
dönüştürür ve bir web dashboard'unda canlı olarak gösterir.

> **Durum: Aşama 0 — iskelet.** Dosya yapısı ve veri sözleşmesi hazır;
> iş mantığı henüz yazılmadı.

Tüm tasarım kararları ve gerekçeleri: [`docs/DESIGN.md`](docs/DESIGN.md)

## Kurulum: TODO

Şimdilik çalışan adımlar:

```bash
# Python bağımlılıkları
.venv/Scripts/pip install -e ".[dev]"

# Testler
.venv/Scripts/pytest

# API (iskelet — endpoint gövdeleri henüz boş)
.venv/Scripts/uvicorn src.api.app:create_app --factory --reload
```

Ayarlar için `.env.example` dosyasını `.env` olarak kopyalayın. Varsayılanlar
`config.yaml` içindedir; `.env` bunları ezer.

### Açık TODO'lar

- **GPU:** `torch` şu an ultralytics ile CPU sürümü olarak gelebilir. RTX 2060
  üzerinde CUDA kullanmak için PyTorch'un CUDA wheel'i ayrıca kurulmalı.
- **Dashboard:** Node.js henüz kurulu değil. Kurulduktan sonra:
  `cd dashboard && npm install && npm run dev`
- **Docker:** `docker-compose.yml` iki servisi tanımlıyor ama Dockerfile'lar
  yazılmadı; `docker compose up` henüz çalışmaz.
