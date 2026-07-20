"""Telefon IP kamera RTSP/HTTP akisindan kare okuyan FrameSource implementasyonu (canli demo).

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.config import Settings
from src.ingest.frame_source import Frame, FrameSource


class RTSPSource(FrameSource):
    """RTSP akisini cv2.VideoCapture ile okur; akis koptugunda yeniden baglanmayi dener."""

    def __init__(self, settings: Settings) -> None:
        """RTSP URL'ini ve yeniden baglanma gecikmesini ayarlardan alir."""
        # TODO
        pass

    def open(self) -> None:
        """RTSP akisini acar."""
        # TODO: cv2.VideoCapture(rtsp_url)
        pass

    def read(self) -> Frame | None:
        """Siradaki kareyi okur; akis koptuysa None doner."""
        # TODO
        pass

    def close(self) -> None:
        """VideoCapture nesnesini serbest birakir."""
        # TODO
        pass

    @property
    def is_open(self) -> bool:
        """Akis acik mi."""
        # TODO
        pass

    def reconnect(self) -> bool:
        """Kopan akisa yeniden baglanmayi dener; basarili olursa True doner."""
        # TODO (DESIGN §9.2 dayaniklilik): sistem cokmez, log yazar,
        # settings.camera.reconnect_delay_s kadar bekleyip tekrar dener,
        # dashboard "akis koptu" durumunu gorebilmeli.
        pass
