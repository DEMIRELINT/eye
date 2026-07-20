# CLAUDE.md

## Proje
Modüler saha istihbaratı ve video analitik sistemi. Sabit kameradan gelen
görüntüyü tespit → takip → yapılandırılmış olay kaydına dönüştürür,
web dashboard'da gösterir. Üniversite bitirme projesi, 2 kişilik ekip.

Tam tasarım gerekçeleri: `docs/DESIGN.md` — mimari, veri şeması, API sözleşmesi,
teknoloji seçim gerekçeleri için ORAYA BAK, buraya kopyalama.

## Tech Stack
- Python 3.11+, Ultralytics YOLO11n (tespit), BoT-SORT (takip, ReID açık, gmc kapalı)
- FastAPI + WebSocket (backend/API)
- SQLite (kalıcı depolama)
- React (dashboard)
- Docker Compose — 2 servis: `processing`, `api`

## Komutlar
- Kurulum: `.venv/Scripts/pip install -e ".[dev]"`
- Test: `.venv/Scripts/pytest`
- API (dev): `.venv/Scripts/uvicorn src.api.app:create_app --factory --reload`
- Dashboard (dev): `cd dashboard && npm install && npm run dev` — Node.js henüz kurulu değil
- Docker: `docker compose up` — Dockerfile'lar henüz yazılmadı, compose sadece servisleri tanımlıyor

## Proje Yapısı
```
src/ingest/       # FrameSource soyutlaması (FileSource, RTSPSource)
src/inference/    # YOLO11n tespit
src/tracking/     # BoT-SORT
src/storage/      # detection/track/event şeması, SQLite
src/api/          # FastAPI route'ları, WebSocket
dashboard/        # React
docs/DESIGN.md    # tam tasarım raporu — kararların gerekçesi
```

## KESİN KURALLAR — bunları asla ihlal etme
1. **v1'de v2 özelliği ekleme.** Doğal dil arama, İHA desteği, anomali tespiti,
   sahne segmentasyonu, 3D algılama, mesaj kuyruğu, TensorRT — hiçbiri v1'de YOK.
   "İyileştireyim" diye bunlardan birini eklersen, kapsamı bozmuş olursun. Bunlardan
   biri gerçekten gerekiyor gibi görünüyorsa, EKLEMEDEN ÖNCE SOR.
2. **Ham kanıt karesi asla değiştirilmez.** Bounding box çizilmiş görüntü SADECE
   dashboard'a giden akışta olur, diskteki `evidence_frame` orijinal kalır ve
   SHA-256 hash'i kayıtta durur.
3. **5 katman birbirinin iç yapısını import etmez.** Sadece `docs/DESIGN.md`
   §5'teki JSON şeması üzerinden konuşurlar.
4. **Confidence threshold, model adı, API anahtarları — hiçbiri hardcode edilmez.**
   Config dosyasından okunur.
5. **`main` branch'e doğrudan push yok. Solo/tek geliştiricili branch'lerde
   push+PR+merge kullanıcı onayı beklenmeden otomatik yapılabilir (bkz. §Git İş
   Akışı). Takım arkadaşının açtığı PR'larda bu istisna GEÇERLİ DEĞİL — mutlaka
   kullanıcı review'i ve onayı gerekir, otomatik merge edilmez.**
6. **Ham video/görüntü verisi asla commit edilmez.** `frames/`, `*.mp4`, `*.avi`
   gitignore'da olmalı. Sadece kısa, anonimleştirilmiş örnek klipler repoya girebilir.

## Konvansiyonlar
- Docstring + tip belirteci (type hint) olmayan public fonksiyon yazma.
- Test yoksa yeni bir data dönüşüm fonksiyonu (detection→track→event) tamamlanmış sayılmaz.
- Türkçe: kullanıcıya görünen metinler (event description, UI). İngilizce: kod,
  değişken/fonksiyon adları, commit mesajları.

## Git İş Akışı
Her aşama bitince: push yap, PR aç, PR açıklamasına değişen dosyaları ve
pytest sonucunu yaz, SONRA merge et — hepsini kendin yap, kullanıcıdan onay
BEKLEME. Merge sonrası branch temizliğini de kendin yap. Merge ettikten sonra
kullanıcıya kısa bir özet göster: ne değişti, testler geçti mi.
(Not: Bu kural sadece tek geliştiricili/solo branch'ler için geçerli. Takım
arkadaşının PR'ları geldiğinde bu kural GEÇERSİZDİR — o PR'lar mutlaka
kullanıcı onayı bekler, otomatik merge edilmez.)

## Ben kimim (Claude Code'a not)
İki geliştirici de bu alanda ilk kez çalışıyor, elle kod yazma deneyimleri sınırlı.
Bu yüzden: açıklayıcı ol ama abartma, karmaşık/"akıllı" kısayollardan kaçın,
kritik bir tasarım kararını (§KESİN KURALLAR dışında) değiştirmeden önce sor.
