"""Kayitli video dosyasindan kare okuyan FrameSource implementasyonu (gelistirme/test kaynagi).

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.config import Settings
from src.ingest.frame_source import Frame, FrameSource


class FileSource(FrameSource):
    """Diskteki bir video dosyasini cv2.VideoCapture ile okur."""

    def __init__(self, settings: Settings) -> None:
        """Dosya yolunu ayarlardan (settings.camera.source) alir."""
        # TODO
        pass

    def open(self) -> None:
        """Video dosyasini acar."""
        # TODO: cv2.VideoCapture(dosya_yolu)
        pass

    def read(self) -> Frame | None:
        """Siradaki kareyi okur; video bittiginde None doner."""
        # TODO
        pass

    def close(self) -> None:
        """VideoCapture nesnesini serbest birakir."""
        # TODO
        pass

    @property
    def is_open(self) -> bool:
        """Dosya acik mi."""
        # TODO
        pass
