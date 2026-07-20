"""Detector'un sinif normalizasyonu, esik filtresi ve sema donusumunu dogrular.

Iki katman:
  1. Hizli testler - gercek YOLO CALISTIRMAZ, model indirmez. Detector'un saf
     donusum mantigi (build_detections / normalize_class_name) dogrudan cagirilir.
  2. @pytest.mark.slow ile isaretli smoke test - gercek modeli yukler. Duz
     `pytest` bunu atlar (pyproject.toml'daki addopts), `pytest -m slow` calistirir.
"""

from datetime import datetime, timezone

import numpy as np
import pytest

from src.config import Settings
from src.inference.detector import Detector, RawBox
from src.storage.schemas import Detection

FRAME_TS = datetime(2026, 7, 13, 14, 32, 7, tzinfo=timezone.utc)


def _detector(confidence_threshold: float = 0.5) -> Detector:
    """Verilen esikle bir Detector uretir; get_settings() onbellegine dokunmaz."""
    settings = Settings(
        camera={"camera_id": "cam-01"},
        detection={"confidence_threshold": confidence_threshold},
    )
    return Detector(settings)


def _box(coco_class: str, confidence: float = 0.9) -> RawBox:
    """Test icin tek bir ham kutu uretir."""
    return RawBox(coco_class=coco_class, confidence=confidence, xyxy=(10.0, 20.0, 50.0, 80.0))


@pytest.mark.parametrize(
    ("coco_class", "expected"),
    [
        ("person", "person"),
        ("car", "vehicle"),
        ("truck", "vehicle"),
        ("bus", "vehicle"),
        ("bicycle", "bicycle"),
        ("motorcycle", "bicycle"),
    ],
)
def test_normalize_class_name_maps_coco_classes(coco_class: str, expected: str) -> None:
    """DESIGN §2'deki sinif haritasi: car/truck/bus -> vehicle, iki tekerlekli -> bicycle."""
    assert _detector().normalize_class_name(coco_class) == expected


def test_normalize_class_name_returns_none_for_uninteresting_class() -> None:
    """Ilgilenilmeyen bir COCO sinifi None doner (sonra elenir)."""
    assert _detector().normalize_class_name("dog") is None


def test_build_detections_drops_uninteresting_classes() -> None:
    """Ilgilenilmeyen siniflar sonuca girmez, ilgilenilenler girer."""
    detections = _detector().build_detections(
        [_box("dog"), _box("chair"), _box("person")], FRAME_TS
    )

    assert len(detections) == 1
    assert detections[0].object_class == "person"


def test_build_detections_applies_confidence_threshold() -> None:
    """Esigin altindaki tespitler elenir, esitte ve ustunde olanlar kalir."""
    detections = _detector(confidence_threshold=0.5).build_detections(
        [_box("car", confidence=0.49), _box("car", confidence=0.5), _box("car", confidence=0.91)],
        FRAME_TS,
    )

    assert [round(d.confidence, 2) for d in detections] == [0.5, 0.91]


def test_confidence_threshold_comes_from_settings() -> None:
    """Esik koda sabit yazilmamis: ayari degistirmek sonucu degistirir (KESIN KURAL 4)."""
    boxes = [_box("car", confidence=0.6)]

    assert len(_detector(confidence_threshold=0.5).build_detections(boxes, FRAME_TS)) == 1
    assert len(_detector(confidence_threshold=0.9).build_detections(boxes, FRAME_TS)) == 0


def test_build_detections_converts_xyxy_to_schema_bbox() -> None:
    """xyxy (kosegen) formati semadaki [x, y, genislik, yukseklik]'e cevrilir."""
    detections = _detector().build_detections([_box("person")], FRAME_TS)

    # (10, 20, 50, 80) -> x=10, y=20, genislik=40, yukseklik=60
    assert detections[0].bbox == (10, 20, 40, 60)


def test_build_detections_returns_schema_objects() -> None:
    """Donen nesneler yeni bir veri yapisi degil, semadaki Detection'dir (KESIN KURAL 3)."""
    detection = _detector().build_detections([_box("truck")], FRAME_TS)[0]

    assert isinstance(detection, Detection)
    assert detection.frame_ts == FRAME_TS
    assert detection.camera_id == "cam-01"
    # JSON sozlesmesinde alan adi "class" (object_class degil) - DESIGN §5.
    assert detection.model_dump(by_alias=True)["class"] == "vehicle"


def test_detection_ids_are_unique_and_sequential() -> None:
    """Her tespit DESIGN §5 formatinda ayri bir id alir."""
    detector = _detector()
    first = detector.build_detections([_box("person"), _box("car")], FRAME_TS)
    second = detector.build_detections([_box("person")], FRAME_TS)

    assert [d.detection_id for d in first] == ["det_00001", "det_00002"]
    assert [d.detection_id for d in second] == ["det_00003"]


def test_build_detections_returns_empty_list_for_no_boxes() -> None:
    """Hicbir kutu yoksa bos liste doner (None degil)."""
    assert _detector().build_detections([], FRAME_TS) == []


@pytest.mark.slow
def test_detect_on_synthetic_frame_does_not_raise() -> None:
    """Gercek model sentetik bir karede exception atmadan calisir (smoke test).

    Ilk calistirmada yolo11n.pt internetten iner; bu yuzden slow isaretli.
    """
    detector = Detector(Settings())
    detector.load()

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    detections = detector.detect(frame)

    # Bos karede tespit beklemiyoruz; onemli olan cagrinin patlamamasi.
    assert isinstance(detections, list)
    assert all(isinstance(d, Detection) for d in detections)
