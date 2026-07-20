# Modüler Saha İstihbaratı ve Video Analitik Sistemi
## Teknik Tasarım ve Geliştirme Raporu (v1)

> Bu doküman, projenin tüm tasarım kararlarını ve gerekçelerini içerir.
> Geliştirme aşamasında Claude Code'a bağlam (context) olarak verilmek üzere hazırlanmıştır.
> Buradaki kararlar tartışılmış ve kesinleşmiştir; Claude Code bu kararlara uymalı,
> değiştirmek istediği bir karar varsa önce gerekçesiyle sormalıdır.

---

## 1. Proje Özeti

**Ne yapıyor:** Sabit kameradan gelen video akışını alır; insan, araç ve
bisiklet/motosiklet sınıflarını tespit eder; her nesneye kalıcı bir kimlik (track ID)
atayıp zaman içinde takip eder; anlamlı olayları ("kişi alana girdi" gibi)
yapılandırılmış, kanıt-bütünlüklü kayıtlara dönüştürür ve bir web dashboard'unda
canlı olarak gösterir.

**Bağlam:** Üniversite 4. sınıf bitirme projesi. 2 kişilik ekip. Açık kaynak
teknolojiler tercih edilir. Proje ileride yarışmalara ve TÜBİTAK gibi fonlara
başvuru malzemesi olacak — kod kalitesi ve dokümantasyon buna göre ciddi tutulmalı.

**Kullanım senaryoları (vizyon):** OSINT video doğrulaması, kritik tesis güvenliği,
lojistik hareketlilik analizi, taktik saha gözetlemesi.

---

## 2. Kapsam

### v1 (MVP — şu an geliştirilen)
- Video kaynağı: kayıtlı dosya (geliştirme/test) + telefon IP kamera RTSP akışı (canlı demo)
- Nesne tespiti: insan, araç, bisiklet/motosiklet (COCO ön-eğitimli model, custom eğitim YOK)
- Nesne takibi: kısa süreli kapanmalara (occlusion) dayanıklı, kalıcı track ID
- Yapılandırılmış veri çıktısı: detection / track / event (3 seviyeli model, bkz. §5)
- Kanıt bütünlüğü: olay anındaki ham kare + SHA-256 hash
- Web dashboard: canlı görüntü + bounding box'lar, olay günlüğü, sistem durum paneli
- 2 Docker container ile çalışır (bkz. §7)

### v2 / Backlog (v1'de KESİNLİKLE yapılmayacak — kod bunlara hazırlıklı ama içermemeli)
- Doğal dil ile hedef arama ("kırmızı araba ara")
- Davranışsal olay kuralları: loitering (bölgede uzun bekleme), sanal bölge
  giriş/çıkışı, çizgi ihlali, ters yön hareketi, uzun süre duran araç
  (mimari bunlara hazır — bkz. §4 Event Engine ve §5 şema notları)
- İHA/drone görüntüsü desteği + açık dataset (VisDrone/UAVDT) entegrasyonu
- Anomali tespiti
- Statik sahne segmentasyonu (ağaç/bina/yol etiketleme)
- 3D/derinlik algılama
- Mesaj kuyruğu (Redis/Kafka), çoklu kamera, TensorRT optimizasyonu

**Kapsam kuralı:** v2 maddelerinden herhangi biri "hazır olmuşken ekleyeyim"
diye v1'e sokulmaz. Modülerlik yeterli hazırlıktır.

---

## 3. Başarı Kriterleri (ölçülebilir hedefler)

| Kriter | Hedef |
|---|---|
| Uçtan uca gecikme (kamera → dashboard'da olay) | ≤ 2-3 saniye |
| Tespit doğruluğu (precision, gözle örnekleme) | ≥ %80 |
| İşleme hızı | ≥ 15 FPS @ 1080p (RTX 2060) |
| Takip kararlılığı | Kısa kapanmalarda (≤ ~1-2 sn) track ID korunmalı |

Performans ölçümü koda baştan gömülmeli: her ana döngü FPS ve gecikmeyi
hesaplayıp `/stats` üzerinden raporlamalı.

---

## 4. Sistem Mimarisi

5 bağımsız katman, tek yönlü veri akışı:

```
FrameSource (soyutlama)
     │
     ▼
[01 Ingest] → [02 Inference] → [03 Tracking] → [04 Event/Storage] → [05 Query/UI]
```

### Katmanlar

**FrameSource (soyut arayüz):** Kaynak-bağımsız kare sağlayıcı. İki implementasyon:
- `FileSource` — kayıtlı video dosyası (geliştirme/test ana kaynağı)
- `RTSPSource` — telefon IP Webcam uygulamasından RTSP/HTTP akışı (canlı demo)
- (`DroneStreamSource` v2'de gelecek — arayüz buna izin vermeli ama implementasyon yazılmayacak)

**01 Ingest:** OpenCV `cv2.VideoCapture` ile kare okuma. GStreamer KULLANILMAYACAK
(tek kamera için gereksiz karmaşıklık). Akış koptuğunda çökmek yerine yeniden
bağlanma denemesi yapmalı (resilience — bkz. §9).

**02 Inference (Tespit):** Ultralytics **YOLO11n** (nano), COCO ön-eğitimli
ağırlıklar. Düz PyTorch/Ultralytics API — ONNX/TensorRT dönüşümü v1'de YOK.
İlgilenilen COCO sınıfları: person, car, truck, bus, bicycle, motorcycle
(car/truck/bus → "vehicle" olarak normalize edilir).

**03 Tracking (Takip):** **BoT-SORT** (Ultralytics entegre tracker). Kritik config:
- `with_reid: True` — görünüm tabanlı yeniden eşleştirme AÇIK
  (direk/nesne arkasında kısa kaybolan hedefin ID'sini korumak için — proje gereksinimi)
- `gmc_method: none` — kamera hareket kompanzasyonu KAPALI (kamera sabit, ms kazancı)

**04 Event Engine / Storage:** KURAL TABANLI olay motoru + kalıcı kayıt (bkz. §5).
Motor, track güncellemelerini dinler ve kayıtlı kural listesini sırayla
değerlendirir; tetiklenen her kural bir Event üretir. Her kural, motor
çekirdeğinden bağımsız tak-çıkar bir birimdir (tek sınıf/fonksiyon; ortak bir
kural arayüzünü implemente eder: track durumu girer, Event veya "yok" çıkar).

v1'de SADECE 3 sistem kuralı vardır: `object_entered` (yeni track açıldı),
`track_lost` (track kayboldu), `track_recovered` (ReID ile geri geldi).

Genişleme yolu (v2): davranışsal kurallar (loitering, sanal bölge giriş/çıkışı,
çizgi ihlali, ters yön, duran araç) YENİ KURAL SINIFI EKLENEREK gelir — motor
çekirdeği, veri şeması ve API değişmez. Bu, §5'teki Event şemasının
`category`/`payload`/`zone_id` alanları ve Track'in `positions` serisiyle
şimdiden desteklenir. v1 bu alanları yalnızca varsayılan değerlerle doldurur
ve HİÇBİR davranışsal kural içermez (kapsam kuralı §2).

Her event için o anki ham kare diske kaydedilir ve SHA-256 hash'i event kaydına yazılır.
Ham kareler HİÇBİR ZAMAN üzerine çizim yapılarak (bbox vb.) kaydedilmez —
kanıt bütünlüğü için orijinal kalmalı. Çizimli görüntü sadece UI'a giden akışta olur.

**05 Query/UI:** FastAPI + WebSocket backend, React dashboard (bkz. §6 ve §8).

### Modülerlik kuralı
Her katman ayrı Python paketi/modülü. Katmanlar arası iletişim SADECE
tanımlı veri sözleşmesi (§5'teki şemalar) üzerinden. Bir katman diğerinin
iç yapısını import etmez. Kaynak değişince (File → RTSP) sağdaki katmanlar
haberdar olmamalı.

---

## 5. Veri Modeli (3 seviye)

```json
// 1) Detection — her karede her nesne için (yüksek hacim, işlem içi)
{
  "detection_id": "det_00123",
  "frame_ts": "2026-07-13T14:32:07.114Z",
  "camera_id": "cam-01",
  "class": "vehicle",
  "confidence": 0.87,
  "bbox": [412, 218, 96, 64]
}

// 2) Track — zaman içinde birleştirilmiş kimlik (tracker çıktısı)
{
  "track_id": "trk_0231",
  "class": "vehicle",
  "first_seen": "2026-07-13T14:31:52.300Z",
  "last_seen": "2026-07-13T14:33:10.900Z",
  "status": "active",
  "positions": [
    ["2026-07-13T14:31:52.300Z", 460, 250],
    ["2026-07-13T14:31:53.100Z", 448, 253]
  ],
  "detection_ids": ["det_00098", "det_00123"]
}

// 3) Event — insan-okur olay kaydı (düşük hacim, dashboard'un gösterdiği)
{
  "event_id": "evt_0089",
  "ts": "2026-07-13T14:32:07.114Z",
  "category": "system",
  "type": "object_entered",
  "track_id": "trk_0231",
  "zone_id": null,
  "payload": {},
  "description": "Araç tespit edildi",
  "evidence_frame": "frames/cam-01/2026-07-13/143207114.jpg",
  "evidence_hash": "sha256:9f2a1c..."
}
```

- `bbox` formatı: `[x, y, genişlik, yükseklik]` (piksel, sol-üst köşe referanslı)
- `positions`: track'in örneklenmiş merkez noktası geçmişi — `[ts, cx, cy]`
  üçlüleri, her karede DEĞİL, ~1-2 Hz'e düşürülerek (1080p@30fps'te her karede
  yazmak gereksiz hacim üretir; 1-2 Hz davranış analizi için yeterli çözünürlük).
  **TASARIM İLKESİ: türetilemeyecek ham veriyi sakla, türetilebileni sorgu
  anında hesapla.** Hız, hareket yönü, bekleme süresi (dwell), rota (trajectory),
  ziyaret edilen bölgeler — HEPSİ bu seriden hesaplanabilir; bu seri
  saklanmazsa hiçbiri geri getirilemez. Bu yüzden şemada `speed`, `direction`,
  `dwell_time` gibi türetilmiş alanlar BİLİNÇLİ OLARAK YOKTUR — v2'de bile
  önce sorgu anında hesaplama tercih edilir, alan olarak ancak ölçülmüş bir
  performans ihtiyacı doğarsa eklenir.
- `status`: `active | lost | closed`
- `category`: `system` (v1'deki tek değer) | `behavioral` (v2'de açılır)
- `type`: AÇIK UÇLU string — kapalı enum değil. v1 değerleri:
  `object_entered | track_lost | track_recovered`. v2 kuralları yeni tipler
  ekler (örn. `loitering`, `zone_entry`, `line_crossing`) — şema değişmez,
  UI bilinmeyen tipleri `description` üzerinden gösterebilmelidir.
- `payload`: kurala özgü ek veri (serbest JSON nesnesi). v1'de her zaman boş `{}`.
  v2 örneği: loitering için `{"duration_s": 95, "zone_id": "zone_03"}`.
- `zone_id`: v1'de her zaman `null`. Sanal bölge/çizgi tanımları v2'de ayrı bir
  `zones` yapısı olarak gelir (config veya tablo: isim + poligon/çizgi
  geometrisi piksel koordinatlarında); şema referans alanını şimdiden rezerve
  eder. v1'de `zones` yapısı OLUŞTURULMAZ.
- Depolama v1: SQLite yeterli. Event + track kalıcı; ham detection kayıtları
  kısa süreli tutulup atılabilir — track'in `positions` serisi sayesinde
  davranış analizi için gereken konum geçmişi kalıcı olarak korunur.
  Ayrı bir DB sunucusu kurulmaz.
- Event `description` alanları Türkçe yazılır (dashboard dili Türkçe).

---

## 6. API Sözleşmesi (FastAPI)

| Endpoint | Metod | Amaç |
|---|---|---|
| `/health` | GET | Ayakta mı kontrolü |
| `/stats` | GET | Anlık FPS, gecikme, aktif takip sayısı, uptime |
| `/events` | GET | Olay listesi; `?type=`, `?from=`, `?to=`, `?track_id=` filtreleri |
| `/events/{event_id}` | GET | Tek olay detayı (track geçmişi + evidence referansı) |
| `/tracks` | GET | Aktif/kapanmış takip listesi |
| `/tracks/{track_id}` | GET | Tek takibin tüm detection geçmişi |
| `/evidence/{event_id}` | GET | Kanıt karesi (görsel) + hash |
| `/live` | WebSocket | Canlı kare (bbox çizili) + yeni olay push bildirimleri |

v2'de `/search?q=` eklenecek (doğal dil arama) — mevcut yapıyı bozmayacak.

---

## 7. Deployment

**2 Docker container** (docker-compose ile):
1. `processing` — Ingest + Inference + Tracking + Event/Storage (tek süreç,
   modüller arası doğrudan fonksiyon çağrısı; GPU erişimi bu container'da)
2. `api` — FastAPI + WebSocket + dashboard statik dosyaları

5 ayrı container YAPILMAYACAK (bilinçli karar: 2 kişilik ekip için operasyonel
yük, modülerlik kod seviyesinde zaten sağlanıyor). Container'lar arası iletişim
için v1'de paylaşımlı SQLite + dosya sistemi yeterli.

**Geliştirme donanımı:** RTX 2060 (6GB VRAM) masaüstü. Model seçimi buna göre
yapıldı; VRAM'i zorlayacak ekleme yapılmamalı.

---

## 8. UI/UX Yönü

**Konsept:** Askeri/istihbarat operasyon konsolu hissi — ciddi, ölçülü.
"Hacker ekranı" klişesi (akan yeşil kod, aşırı animasyon) KESİNLİKLE YASAK.

**Görsel dil (mockup'ta onaylandı, ileride değişebilir — tema değişkenlerle yönetilmeli):**
- Koyu zemin (#0A0D10 civarı), panel (#12171C), ince çizgiler (#232B32)
- Vurgu rengi: amber/bakır (#C98A3B) — radar/kokpit çağrışımı, yeşil DEĞİL
- İkincil vurgu: soğuk mavi (#7BA6C9) araç sınıfı için
- Monospace font (JetBrains Mono) SADECE veri için (saat, ID, koordinat, metrikler)
- Video panelinde köşe reticle (hedefleme çerçevesi) motifi — imza öğe

**Düzen:** Sol geniş panel canlı görüntü (bbox + sınıf + confidence etiketli),
sağ dar panel olay günlüğü (zaman damgalı), alt ince şerit sistem durumu
(FPS / gecikme / aktif takip / uptime). Doğal dil arama kutusu v1'de KOYULMAZ.

**Teknoloji:** React + WebSocket. Tema renkleri CSS değişkenleriyle tanımlanmalı
(kullanıcı ileride paleti değiştirmek isteyebilir).

**Dil:** Dashboard arayüzü Türkçe.

---

## 9. Fonksiyonel Olmayan Gereksinimler

1. **Kanıt bütünlüğü:** Ham kare asla değiştirilmez, üzerine çizim yapılmış hali
   asla "kanıt" olarak saklanmaz. Her evidence karesinin SHA-256 hash'i kayıtta.
2. **Dayanıklılık:** RTSP akışı koptuğunda sistem çökmez; log yazar, otomatik
   yeniden bağlanmayı dener, dashboard'da "akış koptu" durumu görünür.
3. **Confidence eşiği:** Sabit kodlanmaz — config dosyasından ayarlanabilir olmalı
   (varsayılan 0.5 ile başla; gerçek veriyle kalibre edilecek).
4. **Gözlemlenebilirlik:** FPS, gecikme, hata sayısı sistem tarafından ölçülür ve
   `/stats` + dashboard durum panelinde görünür.
5. **Test:** Her modül için en az temel birim testleri (özellikle veri dönüşümleri:
   detection→track→event). Modüller arası sözleşme testleri (şema doğrulama).
6. **Gizlilik (KVKK):** Ham veri (sokak görüntüsü) public repoya KONULMAZ.
   Repo'ya sadece kısa, anonimleştirilmiş/blurlanmış örnek klipler girebilir.
   Rapor/demo görsellerinde yüz ve plakalar blurlanır.

---

## 10. Teknoloji Seçim Gerekçeleri (özet)

| Karar | Alternatif(ler) | Neden bu |
|---|---|---|
| YOLO11n | YOLO26, RT-DETR | YOLO26 çok yeni, topluluk desteği az (Ocak 2026 çıkışlı); RT-DETR transformer tabanlı, 6GB VRAM'de ağır ve Ultralytics ekosistemi kadar olgun değil. YOLO11 stabil, dokümantasyonu güçlü, tracker entegrasyonu hazır. Model değişimi tek satır — v2'de YOLO26'ya geçiş kolay. |
| BoT-SORT | ByteTrack, DeepSORT, OC-SORT | ReID desteğiyle kısa kapanmalarda ID koruması (proje gereksinimi). Ultralytics varsayılan tracker'ı — entegrasyon maliyeti sıfır. Sabit kamerada gmc kapatılarak hız kazanılıyor. |
| OpenCV ingest | GStreamer | Tek kamera için GStreamer gereksiz karmaşıklık. |
| Düz PyTorch | ONNX/TensorRT | RTX 2060 + nano model için performans hedefi optimizasyonsuz tutturulabilir öngörüsü. İlk sprintte FPS ölçümüyle doğrulanacak; yetmezse TensorRT değerlendirilir. |
| SQLite | PostgreSQL vb. | Tek makine, düşük yazma hacmi (event/track). Sunucu kurulum yükü yok. |
| 2 container | 5 container / monolit | Modülerlik kodda; operasyonel yükü 2 kişilik ekibe göre dengele. |

### 10.1 Ölçülmüş bulgu: ReID varsayılan `proximity_thresh` ile işlevsizdi

**Belirti.** BoT-SORT `with_reid: true` ile çalışıyor ve ölçülebilir bir bedel
ödetiyordu (CPU'da ~14.6 ms/kare, uçtan uca %19 FPS kaybı), ancak takip
sonucunu **hiç değiştirmiyordu**. Üç ayrı klipte ReID açık/kapalı koşuları
neredeyse birebir aynı track ID'lerini üretti. Bir kişinin önünden araç geçtiği
~1 saniyelik kapanma testinde (kare 120 → 170) kapanma öncesi `0001, 0003, 0017`
olan kimlikler sonrasında `0025, 0027, 0029` oldu — **hiçbiri korunmadı.**

**Kök sebep — iki aşamalı.**

1. *Kalman kayması.* Kapanmadan önceki kutu titremesi Kalman filtresi tarafından
   hız olarak yorumlanıyor. Ölçüm kesilince bu sahte hız ekstrapole ediliyor ve
   **hareketsiz duran** kişilerin tahmini konumu 25 karede 40–70 piksel kayıyor.
   Kişi geri geldiğinde tahmin kutusuyla gerçek kutunun örtüşmesi sıfıra iniyor.
2. *ReID'in IoU kapısının arkasında olması.* `bot_sort.py:get_dists`:

   ```python
   dists_mask = dists > (1 - self.proximity_thresh)   # dists = IoU mesafesi
   emb_dists[dists_mask] = 1.0                        # ortusme dusukse gorunum YOK SAYILIR
   ```

   Görünüm karşılaştırması yalnızca IoU testini geçen çiftler için yapılıyor.
   (1) örtüşmeyi sıfırladığı için ReID **tam da çözmesi gereken durumda**
   devre dışı kalıyor.

**Düzeltme.** `tracking.proximity_thresh` config'e alındı (KESİN KURAL 4) ve
`0.0` yapıldı. Ara değerler yetmiyor: maske `IoU mesafesi > 1 - eşik` biçiminde
olduğu için, örtüşme tam sıfırken (mesafe = 1.0) kapıyı ancak eşik 0.0 açıyor.

**Ölçüm (aynı klip, kapanma testi, ReID açık):**

| `proximity_thresh` | Korunan kimlik | Toplam track |
|---|---|---|
| 0.1 (ve 0.08) | hiçbiri | 30 |
| 0.05 | 1 / 3 | 30 |
| 0.02 | 1 / 3 | 28 |
| **0.0** | **2 / 3** | **12** |

Kontrol deneyi kazancın gerçekten ReID'den geldiğini doğruluyor: `0.0` ile ReID
**kapalı** 36 track ve korunan kimlik yok; ReID **açık** 12 track ve kimlik
korunuyor. (Sahnedeki gerçek nesne sayısı ~10-12, yani 12 gerçeğe yakın.)

**Bilinen bedel.** `0.0` uzamsal kısıtı tamamen kaldırır; benzer görünen iki
araç birleşebiliyor (bir track'in kutu genişliği 951→155 piksel değişerek ön
plandaki arabayla uzaktaki aracı birleştirdi). Aynı sebeple bir yaya track'i
geçen bir araçla eşleşip ömrü ortasında sınıf değiştirebiliyor — canlı koşuda
aynı `track_id` altında hem "Kişi tespit edildi" hem "Araç takibi kayboldu"
olayları gözlendi. `appearance_thresh` de config'e alındı ama bu bulguda etkisiz
çıktı (0.4 / 0.25 sonucu değiştirmedi); ikinci ayar düğmesi olarak kalibrasyon
fazına bırakıldı.

**Durum.** Mekanizma doğrulandı ve çalışıyor; **üretimde kullanılacak
`proximity_thresh` değeri henüz kararlaştırılmadı** — açık konu olarak §13'te
takip ediliyor. `with_reid: false` varsayılanı o karara kadar değişmez.

**Genel ders.** Bir ayarın açık olması çalıştığı anlamına gelmiyor. `with_reid`
`true` görünüyor, ReID modeli yükleniyor, CPU harcıyor — ama sonuca etkisi sıfır.
Bunu ancak A/B ölçümü ortaya çıkardı; kod okumakla ya da log'a bakmakla değil.

---

## 11. Ekip ve Süreç

- 2 kişi. **Hacı:** Inference + Tracking modülleri, PR review/merge yetkisi,
  mimari sahipliği. **Ekip arkadaşı:** Ingest + Storage + API iskeleti.
- `main` branch korumalı; her iş ayrı branch; PR + review olmadan merge yok.
- 2 haftalık sprintler; her sprint sonunda çalışan demo.
- Deney kayıtları (hangi config, hangi sonuç) Notion'da tutulur — MLflow/W&B kurulmaz.
- Her iki geliştirici de Claude Code kullanır. Kod, ilk kez bu alanda çalışan
  geliştiriciler tarafından REVIEW EDİLEBİLİR olmalı: açık isimlendirme,
  kritik noktalarda kısa yorumlar, sürpriz "akıllılık" yok.

---

## 12. Demo Senaryosu (geliştirme bu akışa hizalanır)

1. Balkon kamerası (telefon RTSP) canlı, dashboard açık
2. Kişi kadraja girer → tespit + bbox + günlükte "Kişi tespit edildi"
3. Kişi direk arkasından geçer, 1-2 sn kaybolur → **track ID korunur**,
   günlükte "yeniden eşleştirildi" — ReID'nin canlı kanıtı (demonun ana anı)
4. Araç/bisiklet geçer → farklı sınıf, ayrı takip
5. Alt şeritte FPS/gecikme canlı akar
6. Kapanış: mimari diyagram + "5 bağımsız modül, ≤3sn gecikme, hash'li kanıt kaydı"

Her sprint çıktısı bu senaryonun bir parçasını çalışır hale getirmeli.

---

## 13. Açık Konular (henüz kararlaştırılmadı — geliştirmeyi bloklamaz)

- Proje ismi (marka) — Hacı ekibiyle kararlaştıracak; kodda geçici ad kullanılabilir,
  isim hard-code edilmemeli (config'den okunmalı)
- Video verisi henüz çekilmedi (plan: 4-6 kısa oturum, farklı saatler, ~30-45 dk, 1080p) —
  ilk geliştirme herhangi bir örnek videoyla başlayabilir
- Yarışma teması netleşince kapsam pivotu gelebilir — modüler yapı bunun sigortası
- **Üretimde kullanılacak `tracking.proximity_thresh` değeri.** ReID mekanizması
  doğrulandı ve çalışıyor (§10.1): kapanma sonrası kimlik korunuyor ve hayalet
  track sayısı 36'dan 12'ye indi. Ancak üretim değeri, **yanlış birleşme riski**
  ile **kimlik geri kazanımı** arasında bir denge gerektiriyor — ölçülen uçta
  (`0.0`) uzamsal kısıt tamamen kalktığı için benzer görünen iki araç
  birleşebiliyor, hatta bir yaya track'i geçen bir araçla eşleşip ömrü ortasında
  sınıf değiştirebiliyor (aynı `track_id` altında hem "Kişi tespit edildi" hem
  "Araç takibi kayboldu" olayları görüldü). Tam kalibrasyon fazında karara
  bağlanacak: GPU (CUDA wheel) + geniş ve temsili veri ile `proximity_thresh`,
  `appearance_thresh` ve gerekirse eşleştirmede sınıf uyumu zorunluluğu birlikte
  değerlendirilecek. `with_reid: false` varsayılanı bu karara kadar aynen kalır
  (CPU performans gerekçesi değişmedi).
