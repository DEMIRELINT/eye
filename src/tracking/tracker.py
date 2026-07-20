"""BoT-SORT tracker sarmalayicisi (DESIGN §4).

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.config import Settings
from src.ingest.frame_source import Frame
from src.storage.schemas import Detection, Track


class Tracker:
    """Detection'lara kalici track ID atar ve Track kayitlarini gunceller."""

    def __init__(self, settings: Settings) -> None:
        """Tracker ayarlarini (with_reid, gmc_method) config'den alir."""
        # TODO: settings.tracking.* degerleriyle BoT-SORT'u yapilandir.
        # with_reid=True kisa kapanmalarda ID korumasi icin sart (proje gereksinimi),
        # gmc_method="none" kamera sabit oldugu icin.
        pass

    def update(self, detections: list[Detection], frame: Frame) -> list[Track]:
        """Yeni tespitlerle track'leri gunceller ve guncel track listesini dondurur."""
        # TODO: tracker'i calistir, sonuclari Track semasina donustur.
        pass

    def sample_positions(self, tracks: list[Track]) -> None:
        """Track merkez noktalarini config'deki frekansta ornekleyip positions serisine ekler."""
        # TODO: her karede DEGIL, settings.storage.position_sample_hz frekansinda
        # ornekle (DESIGN §5).
        pass
