"""Kayitli video dosyasindan kare okuyan FrameSource implementasyonu (gelistirme/test kaynagi).

DESIGN §4: bu sinif kaynak detayini (dosya oldugunu) ust katmanlardan gizler.
Ust katmanlar sadece FrameSource arayuzunu bilir.
"""

from pathlib import Path
from types import TracebackType

import cv2

from src.config import PROJECT_ROOT, Settings
from src.ingest.frame_source import Frame, FrameSource

# cv2.CAP_PROP_FPS bazi dosyalarda 0 veya NaN dondurur. Bu bir ayar degil,
# bozuk metadata icin son care; oynatma tamamen durmasin diye kullanilir.
FPS_FALLBACK = 25.0


class FileSource(FrameSource):
    """Diskteki bir video dosyasini cv2.VideoCapture ile okur."""

    def __init__(self, settings: Settings) -> None:
        """Dosya yolunu ayarlardan (settings.camera.source) alir."""
        source = Path(settings.camera.source)
        # Goreli yollar repo koküne gore cozulur ki script hangi dizinden
        # calistirilirsa calistirilsin ayni dosyayi bulsun.
        self._path: Path = source if source.is_absolute() else PROJECT_ROOT / source
        self._capture: cv2.VideoCapture | None = None
        self._frame_index: int = 0

    def open(self) -> None:
        """Video dosyasini acar; dosya yoksa veya acilamiyorsa hata firlatir."""
        if self.is_open:
            return

        if not self._path.is_file():
            raise FileNotFoundError(f"Video dosyasi bulunamadi: {self._path}")

        capture = cv2.VideoCapture(str(self._path))
        if not capture.isOpened():
            capture.release()
            raise RuntimeError(f"Video dosyasi acilamadi (codec desteklenmiyor olabilir): {self._path}")

        self._capture = capture
        self._frame_index = 0

    def read(self) -> Frame | None:
        """Siradaki kareyi okur; video bittiginde veya kaynak kapaliysa None doner."""
        if self._capture is None:
            return None

        ok, frame = self._capture.read()
        if not ok:
            # Dosya sonu normal bir durumdur, hata degil.
            return None

        self._frame_index += 1
        return frame

    def close(self) -> None:
        """VideoCapture nesnesini serbest birakir; birden fazla kez cagrilabilir."""
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    @property
    def is_open(self) -> bool:
        """Dosya acik mi."""
        return self._capture is not None and self._capture.isOpened()

    @property
    def path(self) -> Path:
        """Okunan video dosyasinin cozulmus tam yolu."""
        return self._path

    @property
    def fps(self) -> float:
        """Videonun kendi kare hizi; metadata okunamazsa FPS_FALLBACK doner."""
        if self._capture is None:
            return FPS_FALLBACK

        value = float(self._capture.get(cv2.CAP_PROP_FPS))
        # NaN kendisine esit degildir; bozuk metadata boyle yakalanir.
        if value != value or value <= 0.0:
            return FPS_FALLBACK
        return value

    @property
    def frame_index(self) -> int:
        """Su ana kadar okunan kare sayisi (ilk kare okununca 1 olur)."""
        return self._frame_index

    def __enter__(self) -> "FileSource":
        """with blogu girisinde kaynagi acar."""
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """with blogu cikisinda, hata olsa da kaynagi kapatir."""
        self.close()
