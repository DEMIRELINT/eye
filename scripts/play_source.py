"""Video kaynagini bir OpenCV penceresinde oynatan gelistirme scripti.

Asama 1: kaynak -> ekran. Tespit/takip/kayit YOK (CLAUDE.md KESIN KURAL 1).

Kullanim:
    python scripts/play_source.py
    python scripts/play_source.py --source data/baska_video.mp4
"""

import argparse
import time
from collections import deque

import cv2

from src.config import Settings, get_settings
from src.ingest.file_source import FileSource
from src.ingest.frame_source import Frame

WINDOW_TITLE = "EYE - kaynak onizleme"
# Olculen FPS bu kadar karenin ortalamasi uzerinden hesaplanir; tek kareye
# bakmak sayiyi okunamayacak kadar zipzip oynatiyor.
FPS_WINDOW = 30


def parse_args() -> argparse.Namespace:
    """Komut satiri argumanlarini okur."""
    parser = argparse.ArgumentParser(description="Video kaynagini ekranda oynatir.")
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


def draw_overlay(frame: Frame, frame_index: int, fps: float) -> None:
    """Kare numarasi ve olculen FPS'i karenin sag ust kosesine yazar."""
    height, width = frame.shape[:2]
    lines = [f"Frame: {frame_index}", f"FPS: {fps:.1f}"]

    for row, text in enumerate(lines):
        (text_width, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        x = max(5, width - text_width - 10)
        y = 25 + row * 25
        # Once koyu bir kontur, sonra acik metin: her arka planda okunur kalsin.
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)


def play(settings: Settings) -> None:
    """Kaynagi acar ve kareleri pencerede oynatir; q tusuyla veya video bitince durur."""
    frame_times: deque[float] = deque(maxlen=FPS_WINDOW)

    with FileSource(settings) as source:
        print(f"Oynatiliyor: {source.path} ({source.fps:.1f} fps) - cikmak icin 'q'")
        # Videonun kendi hizinda oynasin diye bekleme suresi metadata'dan gelir.
        delay_ms = max(1, int(1000 / source.fps))

        while True:
            frame = source.read()
            if frame is None:
                print(f"Video bitti. Toplam {source.frame_index} kare okundu.")
                break

            frame_times.append(time.perf_counter())
            draw_overlay(frame, source.frame_index, measured_fps(frame_times))

            cv2.imshow(WINDOW_TITLE, frame)
            if cv2.waitKey(delay_ms) & 0xFF == ord("q"):
                print(f"Kullanici durdurdu ({source.frame_index}. karede).")
                break


def measured_fps(frame_times: deque[float]) -> float:
    """Son karelerin duvar saati zamanlarindan gercek okuma hizini hesaplar."""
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
        play(settings)
    except (FileNotFoundError, RuntimeError) as error:
        print(f"Hata: {error}")
        return 1
    finally:
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
