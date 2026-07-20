"""Ultralytics YOLO11n ile nesne tespiti yapan sarmalayici (DESIGN §4).

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.config import Settings
from src.ingest.frame_source import Frame
from src.storage.schemas import Detection


class Detector:
    """Tek bir kareden Detection listesi ureten tespit modulu."""

    def __init__(self, settings: Settings) -> None:
        """Model adini ve confidence esigini ayarlardan alir; modeli yukler."""
        # TODO: settings.detection.model_name ile YOLO modelini yukle.
        # Esik ASLA burada sabit yazilmaz: settings.detection.confidence_threshold
        pass

    def detect(self, frame: Frame) -> list[Detection]:
        """Verilen karedeki ilgilenilen nesneleri tespit edip Detection listesi dondurur."""
        # TODO: modeli calistir, confidence esiginin altindakileri ele,
        # sonuclari Detection semasina donustur.
        pass

    def normalize_class_name(self, coco_class: str) -> str:
        """COCO sinif adini projenin sinif adina cevirir (car/truck/bus -> vehicle)."""
        # TODO: person -> person, car/truck/bus -> vehicle,
        # bicycle/motorcycle -> bicycle (DESIGN §4)
        pass
