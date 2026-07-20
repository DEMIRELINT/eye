"""Video kaynagini oynatip tespit + takip + olay uretimini calistiran gelistirme scripti.

Asama 4: kaynak -> tespit -> takip -> olay -> SQLite + kanit karesi -> ekran.
API, WebSocket ve dashboard YOK (CLAUDE.md KESIN KURAL 1).

Cizim yalnizca ekrana giden kare uzerinde yapilir; diske yazilan kanit karesi
HAM haliyle kalir (KESIN KURAL 2). Bunu saglayan sey dongudeki sira:
motor cizimden ONCE cagirilir.

Kullanim:
    python scripts/play_source.py
    python scripts/play_source.py --source data/baska_video.mp4
"""

import argparse
import time
from collections import deque

import cv2
import numpy as np

from src.config import Settings, get_settings
from src.events.engine import EventEngine
from src.events.system_rules import ObjectEnteredRule, TrackLostRule, TrackRecoveredRule
from src.inference.detector import Detector
from src.ingest.file_source import FileSource
from src.ingest.frame_source import Frame
from src.storage.repository import Repository
from src.storage.schemas import Detection, Event, Track
from src.tracking.tracker import Tracker

WINDOW_TITLE = "EYE - kaynak onizleme"
# Olculen FPS bu kadar karenin ortalamasi uzerinden hesaplanir; tek kareye
# bakmak sayiyi okunamayacak kadar zipzip oynatiyor.
FPS_WINDOW = 30

# Altin aci (137.508 derece): ardisik track ID'lere HSV cemberinde birbirinden
# mumkun oldugunca uzak renkler verir ve uzun sure tekrar etmez.
#
# NEDEN boyle: onceki surumde 6 renklik sabit bir palet vardi ve renk
# "track_id % 6" ile secilirdi. Renk ID'ye bagliydi ki ID degisimi ekranda
# hemen gorulsun - ama 6 renkle trk_0001 ile trk_0025 AYNI renge dusuyordu,
# yani kimlik degisimi tam da gizlenmesi gereken yerde gizleniyordu.
# (Bu, ReID deneyinde gercek bir yanlis okumaya yol acti.)
GOLDEN_ANGLE_DEG = 137.508


def parse_args() -> argparse.Namespace:
    """Komut satiri argumanlarini okur."""
    parser = argparse.ArgumentParser(description="Video kaynagini tespitlerle ekranda oynatir.")
    parser.add_argument(
        "--source",
        default=None,
        help="Video dosyasi yolu. Verilmezse config.yaml'daki camera.source kullanilir.",
    )
    return parser.parse_args()


def resolve_settings(source_override: str | None) -> Settings:
    """Ayarlari dondurur; --source verilmisse kopya uzerinde camera.source'u ezer."""
    settings = get_settings()
    if source_override is None:
        return settings

    # get_settings() lru_cache'li: onbellekteki nesneyi bozmamak icin kopya uzerinde calis.
    overridden = settings.model_copy(deep=True)
    overridden.camera.source = source_override
    return overridden


def draw_tracks(frame: Frame, tracks: list[Track], detections: list[Detection]) -> int:
    """Her aktif track icin kutuyu ve "#id sinif guven" etiketini cizer.

    Kutu koordinati Track semasinda YOKTUR (DESIGN §5 bilincli olarak kutu
    tutmaz), bu yuzden track'in bu karedeki detection_id'si uzerinden ilgili
    Detection'a geri gidilir. Cizilen track sayisi dondurulur.
    """
    by_id = {detection.detection_id: detection for detection in detections}
    drawn = 0

    for track in tracks:
        if track.status != "active" or not track.detection_ids:
            continue
        detection = by_id.get(track.detection_ids[-1])
        if detection is None:
            continue

        x, y, width, height = detection.bbox
        color = track_color(track.track_id)
        cv2.rectangle(frame, (x, y), (x + width, y + height), color, 2)

        label = f"#{_numeric_track_id(track.track_id)} {track.object_class} {detection.confidence:.2f}"
        # Etiket kutunun ustune yazilir; kare tepesindeyse kutunun icine kayar.
        label_y = y - 6 if y - 6 > 10 else y + 16
        cv2.putText(frame, label, (x, label_y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(frame, label, (x, label_y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        drawn += 1

    return drawn


def _numeric_track_id(track_id: str) -> int:
    """"trk_0231" -> 231; ekranda kisa okunsun diye."""
    _, _, digits = track_id.partition("_")
    return int(digits) if digits.isdigit() else 0


def track_color(track_id: str) -> tuple[int, int, int]:
    """Track ID'den kararli ve birbirinden ayirt edilebilir bir BGR renk uretir.

    Ayni ID her kosuda ayni rengi alir (Python'un hash'i tohumlandigi icin
    hash() KULLANILMAZ); ardisik ID'ler altin aci sayesinde cok farkli renkler alir.
    """
    hue = int((_numeric_track_id(track_id) * GOLDEN_ANGLE_DEG) % 180)  # OpenCV'de ton 0-179
    pixel = np.uint8([[[hue, 200, 255]]])  # canli ve parlak: koyu arka planda okunur
    blue, green, red = cv2.cvtColor(pixel, cv2.COLOR_HSV2BGR)[0][0]
    return int(blue), int(green), int(red)


def log_events(events: list[Event]) -> None:
    """Uretilen her olayi konsola tek satir Turkce log olarak yazar."""
    for event in events:
        print(f"[{event.ts.strftime('%H:%M:%S')}] {event.description} ({event.track_id})")


def draw_overlay(
    frame: Frame,
    frame_index: int,
    process_fps: float,
    detection_count: int,
    track_count: int,
    event_count: int,
) -> None:
    """Kare numarasi, islem FPS'i, tespit/track ve olay sayisini sag ust koseye yazar."""
    height, width = frame.shape[:2]
    lines = [
        f"Frame: {frame_index}",
        # DESIGN §3'un olctugu sayi bu: okuma + tespit + takip + olay + cizim dahil dongu hizi.
        f"Islem FPS: {process_fps:.1f}",
        f"Tespit: {detection_count}",
        f"Track: {track_count}",
        f"Event: {event_count}",
    ]

    for row, text in enumerate(lines):
        (text_width, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        x = max(5, width - text_width - 10)
        y = 25 + row * 25
        # Once koyu bir kontur, sonra acik metin: her arka planda okunur kalsin.
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)


def play(settings: Settings, repository: Repository) -> None:
    """Kaynagi acar, her kareye tespit/takip/olay isler ve gosterir; 'q' ile durur."""
    frame_times: deque[float] = deque(maxlen=FPS_WINDOW)

    detector = Detector(settings)
    tracker = Tracker(settings)
    # Kural listesi motora DISARIDAN verilir; motor hangi kurallarin var
    # oldugunu bilmez (DESIGN §4). Yeni kural eklemek = bu listeye bir satir.
    engine = EventEngine(
        settings,
        repository,
        [ObjectEnteredRule(), TrackLostRule(), TrackRecoveredRule()],
    )
    # Model yuklemeleri (ve gerekirse indirmeleri) dongu baslamadan yapilir ki
    # ilk karenin suresi FPS olcumunu bozmasin.
    detector.load()
    tracker.load()
    event_count = 0

    # WINDOW_NORMAL: kullanici pencereyi fareyle kucultup buyutebilsin.
    cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)

    with FileSource(settings) as source:
        print(f"Oynatiliyor: {source.path} ({source.fps:.1f} fps) - cikmak icin 'q'")
        # Ekrandaki sayi son FPS_WINDOW karenin hizi; bu ikisi ise tum kosunun
        # ortalamasini vermek icin tutulur.
        started_at = time.perf_counter()
        processed = 0

        while True:
            frame = source.read()
            if frame is None:
                print(f"Video bitti. Toplam {source.frame_index} kare okundu.")
                break

            detections = detector.detect(frame)
            tracks = tracker.update(detections, frame)

            # SIRA KRITIK (KESIN KURAL 2): motor CIZIMDEN ONCE cagirilir.
            # Kanit karesi bu ham goruntuden yazilir; draw_tracks() kareyi
            # yerinde degistirdigi icin sonra cagirmak kanita bbox bulastirirdi.
            events = engine.process(tracks, frame)
            log_events(events)
            event_count += len(events)

            track_count = draw_tracks(frame, tracks, detections)
            processed += 1

            # Zaman damgasi tespit+takip+olaydan SONRA alinir ki olculen hiz onlari kapsasin.
            frame_times.append(time.perf_counter())
            draw_overlay(
                frame,
                source.frame_index,
                measured_fps(frame_times),
                len(detections),
                track_count,
                event_count,
            )

            cv2.imshow(WINDOW_TITLE, frame)
            # waitKey(1): video kendi fps'ine yapay olarak yavaslatilmaz, boylece
            # ekrandaki sayi gercek islem hizini gosterir.
            if cv2.waitKey(1) & 0xFF == ord("q"):
                print(f"Kullanici durdurdu ({source.frame_index}. karede).")
                break

    elapsed = time.perf_counter() - started_at
    if processed > 0 and elapsed > 0.0:
        print(f"Ortalama islem hizi: {processed / elapsed:.1f} FPS ({processed} kare / {elapsed:.1f} sn)")
    print(f"Uretilen olay sayisi: {event_count} - kayit: {repository.path}")


def measured_fps(frame_times: deque[float]) -> float:
    """Son karelerin duvar saati zamanlarindan gercek isleme hizini hesaplar."""
    if len(frame_times) < 2:
        return 0.0

    elapsed = frame_times[-1] - frame_times[0]
    if elapsed <= 0.0:
        return 0.0
    return (len(frame_times) - 1) / elapsed


def main() -> int:
    """Giris noktasi; hata durumunda kisa bir mesajla 1 doner."""
    args = parse_args()
    settings = resolve_settings(args.source)

    try:
        # with: semayi hazirlar ve hata olsa da baglantiyi kapatir.
        with Repository(settings) as repository:
            play(settings, repository)
    except (FileNotFoundError, RuntimeError) as error:
        print(f"Hata: {error}")
        return 1
    finally:
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
