"""Uc sistem kuralinin ve motor cekirdeginin davranisini dogrular.

Hizli testler: gercek video, model veya data/eye.db YOK. Track gecisleri elle
kurulur, kanit kareleri tmp_path'e yazilir.
"""

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from src.config import Settings
from src.events.engine import EventEngine
from src.events.rule import Rule
from src.events.system_rules import ObjectEnteredRule, TrackLostRule, TrackRecoveredRule
from src.storage.repository import Repository
from src.storage.schemas import Event, Track, TrackStatus

TS = datetime(2026, 7, 13, 14, 32, 7, tzinfo=timezone.utc)


def _track(status: TrackStatus = "active", object_class: str = "person") -> Track:
    """Test icin verilen durumda bir Track uretir."""
    return Track(
        track_id="trk_0231",
        object_class=object_class,
        first_seen=TS,
        last_seen=TS + timedelta(seconds=2),
        status=status,
        positions=[(TS, 100.0, 200.0)],
        detection_ids=["det_00001"],
    )


def _engine(tmp_path: Path, rules: list[Rule]) -> tuple[EventEngine, Repository]:
    """Gecici DB ve gecici kanit dizini uzerinde bir motor kurar."""
    settings = Settings(
        camera={"camera_id": "cam-01"},
        storage={
            "database_path": str(tmp_path / "test.db"),
            "evidence_dir": str(tmp_path / "frames"),
        },
    )
    repository = Repository(settings)
    repository.initialize_schema()
    return EventEngine(settings, repository, rules), repository


def _frame() -> np.ndarray:
    """Uzerinde hicbir cizim olmayan sentetik bir kare."""
    return np.full((48, 64, 3), 120, dtype=np.uint8)


# --- kurallar ------------------------------------------------------------


def test_object_entered_fires_only_for_new_tracks() -> None:
    """Kural sadece daha once gorulmemis (previous_status None) track'te tetiklenir."""
    rule = ObjectEnteredRule()

    assert rule.evaluate(_track(), None) is not None
    assert rule.evaluate(_track(), "active") is None


def test_track_lost_fires_only_on_active_to_lost() -> None:
    """Kural sadece active -> lost gecisinde tetiklenir."""
    rule = TrackLostRule()

    assert rule.evaluate(_track(status="lost"), "active") is not None
    # Zaten kayipti: yeni bir gecis yok.
    assert rule.evaluate(_track(status="lost"), "lost") is None
    assert rule.evaluate(_track(status="active"), "active") is None


def test_track_recovered_fires_only_on_lost_to_active() -> None:
    """Kural sadece lost -> active gecisinde tetiklenir (DESIGN §12.3 demo ani)."""
    rule = TrackRecoveredRule()

    assert rule.evaluate(_track(status="active"), "lost") is not None
    assert rule.evaluate(_track(status="active"), "active") is None
    assert rule.evaluate(_track(status="lost"), "active") is None


def test_no_rule_fires_when_nothing_changed() -> None:
    """active -> active gecisinde hicbir sistem kurali tetiklenmez."""
    rules = [ObjectEnteredRule(), TrackLostRule(), TrackRecoveredRule()]

    assert [r.evaluate(_track(), "active") for r in rules] == [None, None, None]


def test_event_type_matches_the_rule() -> None:
    """Uretilen Event'in tipi kuralin ilan ettigi event_type ile ayni."""
    rule = ObjectEnteredRule()
    event = rule.evaluate(_track(), None)

    assert event is not None
    assert event.type == rule.event_type == "object_entered"


def test_v1_constant_fields_are_locked() -> None:
    """DESIGN §5: v1'de category "system", payload bos, zone_id None."""
    event = ObjectEnteredRule().evaluate(_track(), None)

    assert event is not None
    assert event.category == "system"
    assert event.payload == {}
    assert event.zone_id is None


def test_description_is_turkish_and_class_aware() -> None:
    """Kullaniciya gorunen metin Turkce ve sinifa gore degisiyor."""
    entered = ObjectEnteredRule()

    person = entered.evaluate(_track(object_class="person"), None)
    vehicle = entered.evaluate(_track(object_class="vehicle"), None)

    assert person is not None and vehicle is not None
    assert person.description == "Kisi tespit edildi"
    assert vehicle.description == "Arac tespit edildi"


def test_event_timestamp_comes_from_the_track() -> None:
    """Olay zamani kare zamanindan gelir, motorun duvar saatinden degil."""
    track = _track()
    event = ObjectEnteredRule().evaluate(track, None)

    assert event is not None
    assert event.ts == track.last_seen


# --- motor cekirdegi -----------------------------------------------------


def test_engine_persists_events_with_id_and_evidence(tmp_path: Path) -> None:
    """Motor kuraldan gelen olaya kimlik + kanit damgalar ve DB'ye yazar."""
    engine, repository = _engine(tmp_path, [ObjectEnteredRule()])

    events = engine.process([_track()], _frame())

    assert len(events) == 1
    event = events[0]
    # Kural bos birakmisti; motor doldurdu.
    assert event.event_id == "evt_0001"
    assert event.evidence_hash.startswith("sha256:")
    assert repository.get_event("evt_0001") == event
    repository.close()


def test_engine_runs_injected_unknown_rule(tmp_path: Path) -> None:
    """DESIGN §4 ILKESI: motor kurallari bilmez.

    Motorun HIC HABERI OLMAYAN yeni bir kural sinifi enjekte edildiginde,
    engine.py'de tek satir degismeden o kural da calisir. "Yeni kural = yeni
    sinif, motor degismez" iddiasinin kanitidir.
    """

    class LoiteringLikeRule(Rule):
        """v2'de gelecek turden, motorun tanimadigi uydurma bir kural."""

        @property
        def event_type(self) -> str:
            """Uretilen olay tipi."""
            return "made_up_future_rule"

        def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
            """Her track icin kosulsuz olay uretir."""
            return Event(
                event_id="",
                ts=track.last_seen,
                type=self.event_type,
                track_id=track.track_id,
                description="Uydurma kural tetiklendi",
                evidence_frame="",
                evidence_hash="",
            )

    engine, repository = _engine(tmp_path, [LoiteringLikeRule()])
    events = engine.process([_track()], _frame())

    assert [e.type for e in events] == ["made_up_future_rule"]
    repository.close()


def test_engine_with_no_rules_produces_nothing(tmp_path: Path) -> None:
    """Kural listesi bossa hicbir olay uretilmez."""
    engine, repository = _engine(tmp_path, [])

    assert engine.process([_track()], _frame()) == []
    assert repository.list_events() == []
    repository.close()


def test_engine_tracks_status_transitions_across_frames(tmp_path: Path) -> None:
    """Motor onceki durumu hatirlar: giris, kayip ve geri donus sirayla uretilir."""
    engine, repository = _engine(
        tmp_path, [ObjectEnteredRule(), TrackLostRule(), TrackRecoveredRule()]
    )

    first = engine.process([_track(status="active")], _frame())
    # Ayni durum tekrar: yeni olay yok.
    second = engine.process([_track(status="active")], _frame())
    third = engine.process([_track(status="lost")], _frame())
    fourth = engine.process([_track(status="active")], _frame())

    assert [e.type for e in first] == ["object_entered"]
    assert second == []
    assert [e.type for e in third] == ["track_lost"]
    assert [e.type for e in fourth] == ["track_recovered"]
    repository.close()


def test_engine_saves_track_on_status_change_only(tmp_path: Path) -> None:
    """Track her karede degil, sadece durum degistiginde yazilir."""
    engine, repository = _engine(tmp_path, [])

    engine.process([_track(status="active")], _frame())
    engine.process([_track(status="active")], _frame())
    assert repository.get_track("trk_0231").status == "active"

    engine.process([_track(status="lost")], _frame())
    assert repository.get_track("trk_0231").status == "lost"
    repository.close()


def test_event_counter_resumes_from_database(tmp_path: Path) -> None:
    """Ikinci kosu sayaci sifirdan baslatmaz (PRIMARY KEY catismasi olmasin)."""
    engine, repository = _engine(tmp_path, [ObjectEnteredRule()])
    engine.process([_track()], _frame())
    repository.close()

    # Ayni DB uzerinde yeni bir motor: sayac kaldigi yerden devam etmeli.
    engine2, repository2 = _engine(tmp_path, [ObjectEnteredRule()])
    events = engine2.process([_track()], _frame())

    assert events[0].event_id == "evt_0002"
    repository2.close()


# --- kanit karesi butunlugu ---------------------------------------------


def test_evidence_hash_matches_the_written_file(tmp_path: Path) -> None:
    """Kayittaki hash gercekten diskteki dosyayi dogrular."""
    engine, repository = _engine(tmp_path, [ObjectEnteredRule()])

    event = engine.process([_track()], _frame())[0]

    written = Path(event.evidence_frame)
    if not written.is_absolute():
        from src.config import PROJECT_ROOT

        written = PROJECT_ROOT / written
    expected = hashlib.sha256(written.read_bytes()).hexdigest()

    assert event.evidence_hash == f"sha256:{expected}"
    repository.close()


def test_engine_does_not_modify_the_frame(tmp_path: Path) -> None:
    """KESIN KURAL 2: motor kendisine verilen ham kareyi degistirmez.

    Kanit karesine bbox bulasmasinin onundeki ilk savunma budur; ikincisi
    scripts/play_source.py'de motorun cizimden ONCE cagrilmasidir.
    """
    engine, repository = _engine(tmp_path, [ObjectEnteredRule()])
    frame = _frame()
    original = frame.copy()

    engine.process([_track()], frame)

    assert np.array_equal(frame, original)
    repository.close()
