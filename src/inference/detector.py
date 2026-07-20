"""Ultralytics YOLO11n ile nesne tespiti yapan sarmalayici (DESIGN §4).

Bu katman disariya SADECE src.storage.schemas.Detection dondurur; Ultralytics'in
kendi Results/Boxes nesneleri bu dosyanin disina cikmaz (CLAUDE.md KESIN KURAL 3).

Model adi, confidence esigi, cihaz ve ilgilenilen sinif listesi ayarlardan gelir;
hicbiri burada sabit yazilmaz (KESIN KURAL 4).
"""

from datetime import datetime, timezone
from typing import NamedTuple

from src.config import Settings
from src.ingest.frame_source import Frame
from src.storage.schemas import Detection

# COCO sinif adi -> projenin sinif adi (DESIGN §2).
# car/truck/bus tek bir "vehicle" altinda toplanir; iki tekerlekliler "bicycle".
# Haritada olmayan her COCO sinifi (dog, chair, ...) ilgilenilmeyen sayilir ve elenir.
COCO_TO_PROJECT_CLASS = {
    "person": "person",
    "car": "vehicle",
    "truck": "vehicle",
    "bus": "vehicle",
    "bicycle": "bicycle",
    "motorcycle": "bicycle",
}


class RawBox(NamedTuple):
    """Model ciktisi ile Detection semasi arasindaki sade ara tip.

    Sadece bu dosyanin ici icin: boylece sema donusumu, gercek YOLO calistirmadan
    (yani model indirmeden) test edilebilir.
    """

    coco_class: str
    confidence: float
    # Ultralytics'in verdigi format: sol-ust ve sag-alt kose (x1, y1, x2, y2).
    xyxy: tuple[float, float, float, float]


class Detector:
    """Tek bir kareden Detection listesi ureten tespit modulu."""

    def __init__(self, settings: Settings) -> None:
        """Ayarlari saklar; modeli HENUZ yuklemez (yukleme icin load() cagirilir)."""
        self._settings = settings
        self._model = None
        # Detection id'leri DESIGN §5'teki "det_00123" formatinda uretilir.
        self._detection_counter = 0

    def load(self) -> None:
        """Model agirligini yukler; ikinci cagrida bir sey yapmaz.

        Agirlik dosyasi (varsayilan yolo11n.pt) diskte yoksa Ultralytics onu
        internetten indirir - bu ilk calistirmada birkac saniye surebilir.
        """
        if self._model is not None:
            return

        # Import burada: pytest'in hizli testleri torch'u yuklemek zorunda kalmasin.
        from ultralytics import YOLO

        model_name = self._settings.detection.model_name
        print(f"Model yukleniyor: {model_name} (diskte yoksa once indirilecek, bekleyin...)")
        self._model = YOLO(model_name)
        print(f"Model hazir: {model_name} (cihaz: {self._settings.detection.device})")

    def detect(self, frame: Frame) -> list[Detection]:
        """Verilen karedeki ilgilenilen nesneleri tespit edip Detection listesi dondurur."""
        if self._model is None:
            self.load()

        detection_settings = self._settings.detection
        results = self._model(
            frame,
            conf=detection_settings.confidence_threshold,
            device=detection_settings.device,
            verbose=False,
        )

        raw_boxes = [box for result in results for box in self._extract_raw_boxes(result)]
        return self.build_detections(raw_boxes, datetime.now(timezone.utc))

    def normalize_class_name(self, coco_class: str) -> str | None:
        """COCO sinif adini projenin sinif adina cevirir; ilgilenilmiyorsa None doner."""
        return COCO_TO_PROJECT_CLASS.get(coco_class)

    def build_detections(self, raw_boxes: list[RawBox], frame_ts: datetime) -> list[Detection]:
        """Ham kutulari filtreleyip Detection semasina cevirir.

        Elenenler: confidence esigin altinda kalanlar ve ilgilenilmeyen siniflar.
        Model zaten conf esigiyle calistirilir, ancak esik burada da uygulanir ki
        mantik modelden bagimsiz olarak test edilebilsin.
        """
        threshold = self._settings.detection.confidence_threshold
        camera_id = self._settings.camera.camera_id

        detections: list[Detection] = []
        for raw in raw_boxes:
            if raw.confidence < threshold:
                continue

            project_class = self.normalize_class_name(raw.coco_class)
            if project_class is None:
                continue

            self._detection_counter += 1
            detections.append(
                Detection(
                    detection_id=f"det_{self._detection_counter:05d}",
                    frame_ts=frame_ts,
                    camera_id=camera_id,
                    object_class=project_class,
                    confidence=raw.confidence,
                    bbox=_xyxy_to_bbox(raw.xyxy),
                )
            )

        return detections

    def _extract_raw_boxes(self, result: object) -> list[RawBox]:
        """Bir Ultralytics Results nesnesini RawBox listesine cevirir."""
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            return []

        # result.names: model'in sinif indeksi -> COCO adi sozlugu.
        class_names = result.names
        raw_boxes: list[RawBox] = []
        for box in boxes:
            class_index = int(box.cls.item())
            x1, y1, x2, y2 = (float(value) for value in box.xyxy[0].tolist())
            raw_boxes.append(
                RawBox(
                    coco_class=class_names[class_index],
                    confidence=float(box.conf.item()),
                    xyxy=(x1, y1, x2, y2),
                )
            )
        return raw_boxes


def _xyxy_to_bbox(xyxy: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    """(x1, y1, x2, y2) kosegen formatini semadaki [x, y, genislik, yukseklik]'e cevirir."""
    x1, y1, x2, y2 = xyxy
    return (round(x1), round(y1), round(x2 - x1), round(y2 - y1))
