"""Tracker'in defter mantigini, durum eslemesini ve pozisyon ornekleme kuralini dogrular.

Iki katman (Asama 2'deki desenle ayni):
  1. Hizli testler - gercek BoT-SORT CALISTIRMAZ. Ultralytics'in ic durumu
     (tracked/lost/removed strack listeleri) sahte nesnelerle taklit edilir,
     boylece Tracker'in kendi mantigi model yuklemeden test edilebilir.
  2. @pytest.mark.slow smoke test - gercek BOTSORT ile update() cagirilir.
"""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from src.config import Settings
from src.storage.schemas import Detection, Track
from src.tracking.tracker import Tracker

START_TS = datetime(2026, 7, 13, 14, 32, 0, tzinfo=timezone.utc)


class _FakeStrack:
    """BoT-SORT'un STrack'inin, Tracker'in okudugu alanlarini taklit eder."""

    def __init__(self, track_id: int, cls_index: int, xyxy: tuple[float, float, float, float], idx: int = 0):
        self.track_id = track_id
        self.cls = cls_index
        self.idx = idx
        self.xyxy = np.array(xyxy, dtype=np.float32)
        self.is_activated = True


class _FakeBotsort:
    """BOTSORT yerine gecen sahte: update() cagrisi hicbir sey yapmaz."""

    def __init__(self) -> None:
        self.tracked_stracks: list[_FakeStrack] = []
        self.lost_stracks: list[_FakeStrack] = []
        self.removed_stracks: list[_FakeStrack] = []

    def update(self, results: object, img: object) -> None:
        """Gercek tracker'in yaptigi eslestirmeyi yapmaz; durum testte elle kurulur."""


def _tracker(position_sample_hz: float = 1.5) -> Tracker:
    """Sahte BoT-SORT takili bir Tracker uretir (gercek model yuklenmez)."""
    settings = Settings(
        camera={"camera_id": "cam-01"},
        storage={"position_sample_hz": position_sample_hz},
    )
    tracker = Tracker(settings)
    tracker._botsort = _FakeBotsort()
    return tracker


def _detection(detection_id: str, ts: datetime, object_class: str = "person") -> Detection:
    """Test icin tek bir Detection uretir."""
    return Detection(
        detection_id=detection_id,
        frame_ts=ts,
        camera_id="cam-01",
        object_class=object_class,
        confidence=0.9,
        bbox=(10, 20, 40, 60),
    )


def _step(
    tracker: Tracker,
    ts: datetime,
    *,
    tracked: list[_FakeStrack] | None = None,
    lost: list[_FakeStrack] | None = None,
    removed: list[_FakeStrack] | None = None,
    detection_id: str = "det_00001",
    object_class: str = "person",
) -> list[Track]:
    """Tek bir kareyi simule eder: sahte tracker durumunu kurup update() cagirir."""
    fake = tracker._botsort
    fake.tracked_stracks = tracked or []
    fake.lost_stracks = lost or []
    fake.removed_stracks = removed or []

    detections = [_detection(detection_id, ts, object_class)]
    # Sinif adi -> indeks eslemesi update() icinde kurulur; sahte strack'ler de
    # ayni indeksi kullanmali.
    return tracker.update(detections, np.zeros((10, 10, 3), dtype=np.uint8))


def test_same_track_keeps_its_id_across_frames() -> None:
    """Ayni track iki karede ayni track_id'yi korur ve detection_ids birikir."""
    tracker = _tracker()
    strack = _FakeStrack(track_id=231, cls_index=0, xyxy=(10, 20, 50, 80))

    _step(tracker, START_TS, tracked=[strack], detection_id="det_00001")
    tracks = _step(tracker, START_TS + timedelta(seconds=1), tracked=[strack], detection_id="det_00002")

    assert len(tracks) == 1
    # DESIGN §5 ornegiyle ayni format.
    assert tracks[0].track_id == "trk_0231"
    assert tracks[0].detection_ids == ["det_00001", "det_00002"]


def test_track_uses_schema_model() -> None:
    """Donen nesne yeni bir veri yapisi degil, semadaki Track'tir (KESIN KURAL 3)."""
    tracker = _tracker()
    tracks = _step(tracker, START_TS, tracked=[_FakeStrack(1, 0, (0, 0, 10, 10))])

    assert isinstance(tracks[0], Track)
    # JSON sozlesmesinde alan adi "class" - DESIGN §5.
    assert tracks[0].model_dump(by_alias=True)["class"] == "person"


def test_first_seen_and_last_seen_come_from_detection_timestamps() -> None:
    """Zaman damgalari kare zamanindan gelir, tracker'in kendi saatinden degil."""
    tracker = _tracker()
    strack = _FakeStrack(1, 0, (0, 0, 10, 10))
    later = START_TS + timedelta(seconds=5)

    _step(tracker, START_TS, tracked=[strack])
    tracks = _step(tracker, later, tracked=[strack])

    assert tracks[0].first_seen == START_TS
    assert tracks[0].last_seen == later


def test_position_is_center_of_bounding_box() -> None:
    """Ornekleneni merkez nokta: (10,20)-(50,80) kutusunun ortasi (30, 50)."""
    tracker = _tracker()
    tracks = _step(tracker, START_TS, tracked=[_FakeStrack(1, 0, (10, 20, 50, 80))])

    ts, cx, cy = tracks[0].positions[0]
    assert (ts, cx, cy) == (START_TS, 30.0, 50.0)


def test_positions_are_sampled_not_recorded_every_frame() -> None:
    """1.5 Hz'de araliktan once gelen kare pozisyon EKLEMEZ, aralik gecince ekler."""
    tracker = _tracker(position_sample_hz=1.5)  # aralik ~0.67 sn
    strack = _FakeStrack(1, 0, (0, 0, 10, 10))

    _step(tracker, START_TS, tracked=[strack])
    # 0.2 sn sonra: cok erken, eklenmemeli.
    early = _step(tracker, START_TS + timedelta(seconds=0.2), tracked=[strack])
    assert len(early[0].positions) == 1

    # 1.0 sn sonra: aralik gecti, eklenmeli.
    later = _step(tracker, START_TS + timedelta(seconds=1.0), tracked=[strack])
    assert len(later[0].positions) == 2


def test_sample_rate_comes_from_settings() -> None:
    """Ornekleme frekansi koda sabit yazilmamis (KESIN KURAL 4)."""
    strack = _FakeStrack(1, 0, (0, 0, 10, 10))
    second_frame_ts = START_TS + timedelta(seconds=0.2)

    slow_tracker = _tracker(position_sample_hz=1.5)  # 0.2 sn cok erken
    _step(slow_tracker, START_TS, tracked=[strack])
    assert len(_step(slow_tracker, second_frame_ts, tracked=[strack])[0].positions) == 1

    fast_tracker = _tracker(position_sample_hz=10.0)  # 0.1 sn aralik, 0.2 sn yeterli
    _step(fast_tracker, START_TS, tracked=[strack])
    assert len(_step(fast_tracker, second_frame_ts, tracked=[strack])[0].positions) == 2


def test_status_transitions_active_lost_recovered_closed() -> None:
    """Durum eslemesi: tracked -> active, lost -> lost, removed -> closed."""
    tracker = _tracker()
    strack = _FakeStrack(77, 0, (0, 0, 10, 10))

    assert _step(tracker, START_TS, tracked=[strack])[0].status == "active"

    ts_lost = START_TS + timedelta(seconds=1)
    assert _step(tracker, ts_lost, lost=[strack])[0].status == "lost"

    # ReID ile geri donus: yeniden aktif, ID ayni kaldi.
    ts_back = START_TS + timedelta(seconds=2)
    recovered = _step(tracker, ts_back, tracked=[strack])[0]
    assert recovered.status == "active"
    assert recovered.track_id == "trk_0077"

    ts_closed = START_TS + timedelta(seconds=3)
    assert _step(tracker, ts_closed, removed=[strack])[0].status == "closed"


def test_closed_track_is_returned_once_then_dropped() -> None:
    """Kapanan track son halini bir kez dondurur, sonra defterden duser."""
    tracker = _tracker()
    strack = _FakeStrack(5, 0, (0, 0, 10, 10))

    _step(tracker, START_TS, tracked=[strack])
    closing = _step(tracker, START_TS + timedelta(seconds=1), removed=[strack])
    assert [t.status for t in closing] == ["closed"]

    # Ayni track hala removed listesinde ama artik dondurulmemeli.
    again = _step(tracker, START_TS + timedelta(seconds=2), removed=[strack])
    assert again == []


def test_lost_track_is_still_returned() -> None:
    """Kaybolan track donuste kalir (Event Engine ileride bunu gorecek)."""
    tracker = _tracker()
    strack = _FakeStrack(9, 0, (0, 0, 10, 10))

    _step(tracker, START_TS, tracked=[strack])
    tracks = _step(tracker, START_TS + timedelta(seconds=1), lost=[strack])

    assert len(tracks) == 1
    assert tracks[0].status == "lost"


def test_class_names_survive_the_int_round_trip() -> None:
    """Sinif adi -> int indeks -> sinif adi donusu bozulmadan geri gelir."""
    tracker = _tracker()

    person = _step(tracker, START_TS, tracked=[_FakeStrack(1, 0, (0, 0, 10, 10))], object_class="person")
    assert person[0].object_class == "person"

    # Ikinci sinif bir sonraki indeksi alir.
    vehicle_ts = START_TS + timedelta(seconds=1)
    vehicle = _step(
        tracker, vehicle_ts, tracked=[_FakeStrack(2, 1, (0, 0, 10, 10))], object_class="vehicle"
    )
    assert {t.object_class for t in vehicle} == {"person", "vehicle"}


def test_empty_detections_do_not_create_tracks() -> None:
    """Tespit gelmeyen karede yeni track acilmaz ve patlamaz."""
    tracker = _tracker()
    tracks = tracker.update([], np.zeros((10, 10, 3), dtype=np.uint8))

    assert tracks == []


@pytest.mark.slow
def test_real_botsort_update_does_not_raise() -> None:
    """Gercek BoT-SORT birkac sentetik karede exception atmadan calisir (smoke test).

    ReID acikken ilk calistirmada reid_model agirligi iner; bu yuzden slow.
    """
    tracker = Tracker(Settings())
    tracker.load()

    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    for step in range(3):
        ts = START_TS + timedelta(seconds=step * 0.1)
        detection = Detection(
            detection_id=f"det_{step:05d}",
            frame_ts=ts,
            camera_id="cam-01",
            object_class="person",
            confidence=0.9,
            # Nesne kare boyunca saga dogru kaysin ki tracker eslestirme yapsin.
            bbox=(50 + step * 5, 60, 40, 80),
        )
        tracks = tracker.update([detection], frame)

        assert isinstance(tracks, list)
        assert all(isinstance(t, Track) for t in tracks)


def test_reid_thresholds_reach_botsort_from_settings() -> None:
    """proximity/appearance esikleri config'den BoT-SORT'a geciyor (KESIN KURAL 4).

    Bu test bir regresyon bekcisidir: proximity_thresh gecmezse ReID, kapanma
    sirasindaki Kalman kaymasi yuzunden sessizce devre disi kalir (DESIGN §10).
    Gercek model yuklenmemesi icin BOTSORT ve ReID kodlayicisi sahteyle degistirilir.
    """
    import ultralytics.trackers.bot_sort as bot_sort

    yakalanan: dict[str, object] = {}

    class _SahteBotsort:
        def __init__(self, args: object) -> None:
            yakalanan["args"] = args

    orijinal = bot_sort.BOTSORT
    bot_sort.BOTSORT = _SahteBotsort
    try:
        tracker = Tracker(
            Settings(tracking={"proximity_thresh": 0.0, "appearance_thresh": 0.42})
        )
        tracker.load()
    finally:
        bot_sort.BOTSORT = orijinal

    args = yakalanan["args"]
    assert args.proximity_thresh == 0.0
    assert args.appearance_thresh == 0.42


def test_appearance_thresh_none_leaves_ultralytics_default() -> None:
    """appearance_thresh None ise Ultralytics'in kendi varsayilanina dokunulmaz."""
    import ultralytics.trackers.bot_sort as bot_sort

    yakalanan: dict[str, object] = {}

    class _SahteBotsort:
        def __init__(self, args: object) -> None:
            yakalanan["args"] = args

    orijinal = bot_sort.BOTSORT
    bot_sort.BOTSORT = _SahteBotsort
    try:
        tracker = Tracker(Settings(tracking={"appearance_thresh": None}))
        tracker.load()
    finally:
        bot_sort.BOTSORT = orijinal

    # botsort.yaml'daki deger korunur.
    assert yakalanan["args"].appearance_thresh == 0.8
