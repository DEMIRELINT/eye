"""docs/DESIGN.md §5'teki ornek JSON'larin semalara birebir uydugunu dogrular.

Bu bir sozlesme testidir: sema ile tasarim dokumani birbirinden ayrilirsa
burasi kirilir.
"""

from src.storage.schemas import Detection, Event, Track

# DESIGN §5'ten birebir kopyalanan ornekler.
DETECTION_JSON = {
    "detection_id": "det_00123",
    "frame_ts": "2026-07-13T14:32:07.114Z",
    "camera_id": "cam-01",
    "class": "vehicle",
    "confidence": 0.87,
    "bbox": [412, 218, 96, 64],
}

TRACK_JSON = {
    "track_id": "trk_0231",
    "class": "vehicle",
    "first_seen": "2026-07-13T14:31:52.300Z",
    "last_seen": "2026-07-13T14:33:10.900Z",
    "status": "active",
    "positions": [
        ["2026-07-13T14:31:52.300Z", 460, 250],
        ["2026-07-13T14:31:53.100Z", 448, 253],
    ],
    "detection_ids": ["det_00098", "det_00123"],
}

EVENT_JSON = {
    "event_id": "evt_0089",
    "ts": "2026-07-13T14:32:07.114Z",
    "category": "system",
    "type": "object_entered",
    "track_id": "trk_0231",
    "zone_id": None,
    "payload": {},
    "description": "Araç tespit edildi",
    "evidence_frame": "frames/cam-01/2026-07-13/143207114.jpg",
    "evidence_hash": "sha256:9f2a1c...",
}


def test_detection_parses_design_example() -> None:
    """Detection ornegi parse edilir ve alanlar korunur."""
    detection = Detection.model_validate(DETECTION_JSON)

    assert detection.detection_id == "det_00123"
    # JSON'daki "class" alani Python'da object_class olarak okunur.
    assert detection.object_class == "vehicle"
    assert detection.confidence == 0.87
    # bbox = [x, y, genislik, yukseklik]
    assert detection.bbox == (412, 218, 96, 64)


def test_track_parses_design_example() -> None:
    """Track ornegi parse edilir ve positions serisi [ts, cx, cy] olarak okunur."""
    track = Track.model_validate(TRACK_JSON)

    assert track.track_id == "trk_0231"
    assert track.status == "active"
    assert len(track.positions) == 2
    assert track.positions[0][1] == 460
    assert track.positions[0][2] == 250
    assert track.detection_ids == ["det_00098", "det_00123"]


def test_track_has_no_derived_fields() -> None:
    """Turetilmis alanlar (speed/direction/dwell_time) semada BULUNMAMALI (DESIGN §5)."""
    field_names = set(Track.model_fields)

    assert "speed" not in field_names
    assert "direction" not in field_names
    assert "dwell_time" not in field_names


def test_event_parses_design_example() -> None:
    """Event ornegi parse edilir; v1 varsayilanlari (zone_id=None, payload={}) korunur."""
    event = Event.model_validate(EVENT_JSON)

    assert event.event_id == "evt_0089"
    assert event.category == "system"
    assert event.type == "object_entered"
    assert event.zone_id is None
    assert event.payload == {}
    assert event.description == "Araç tespit edildi"
    assert event.evidence_hash.startswith("sha256:")


def test_event_type_is_open_ended() -> None:
    """type alani kapali enum degildir: v2 kurallari yeni tip ekleyebilmeli (DESIGN §5)."""
    event = Event.model_validate({**EVENT_JSON, "type": "some_future_v2_type"})

    assert event.type == "some_future_v2_type"
