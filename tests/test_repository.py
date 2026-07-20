"""Repository'nin Event/Track yaz-oku turunu ve filtrelerini dogrular.

Testler gercek data/eye.db'ye DOKUNMAZ: her test tmp_path icinde kendi
veritabanini kurar.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.config import Settings
from src.storage.repository import Repository
from src.storage.schemas import Event, Track

TS = datetime(2026, 7, 13, 14, 32, 7, 114000, tzinfo=timezone.utc)


def _repository(tmp_path: Path) -> Repository:
    """Gecici bir veritabani uzerinde semasi kurulmus Repository dondurur."""
    # get_settings() onbellegine dokunmadan dogrudan ornek olusturuluyor.
    settings = Settings(storage={"database_path": str(tmp_path / "test.db")})
    repository = Repository(settings)
    repository.initialize_schema()
    return repository


def _event(event_id: str = "evt_0089", event_type: str = "object_entered", track_id: str = "trk_0231") -> Event:
    """Test icin DESIGN §5 ornegine uyan bir Event uretir."""
    return Event(
        event_id=event_id,
        ts=TS,
        category="system",
        type=event_type,
        track_id=track_id,
        zone_id=None,
        payload={},
        description="Arac tespit edildi",
        evidence_frame="frames/cam-01/2026-07-13/143207114.jpg",
        evidence_hash="sha256:9f2a1c",
    )


def _track(track_id: str = "trk_0231", status: str = "active") -> Track:
    """Test icin DESIGN §5 ornegine uyan bir Track uretir."""
    return Track(
        track_id=track_id,
        object_class="vehicle",
        first_seen=TS,
        last_seen=TS + timedelta(seconds=30),
        status=status,
        positions=[(TS, 460.0, 250.0), (TS + timedelta(seconds=1), 448.0, 253.0)],
        detection_ids=["det_00098", "det_00123"],
    )


def test_initialize_schema_is_idempotent(tmp_path: Path) -> None:
    """Sema iki kez kurulabilir (CREATE TABLE IF NOT EXISTS)."""
    repository = _repository(tmp_path)
    repository.initialize_schema()

    assert repository.list_events() == []
    repository.close()


def test_event_round_trip(tmp_path: Path) -> None:
    """Yazilan olay birebir geri okunur."""
    repository = _repository(tmp_path)
    repository.save_event(_event())

    loaded = repository.get_event("evt_0089")

    assert loaded == _event()
    repository.close()


def test_track_round_trip_preserves_positions(tmp_path: Path) -> None:
    """positions ucluleri ve detection_ids bozulmadan geri gelir."""
    repository = _repository(tmp_path)
    repository.save_track(_track())

    loaded = repository.get_track("trk_0231")

    assert loaded is not None
    assert loaded.positions == _track().positions
    assert loaded.detection_ids == ["det_00098", "det_00123"]
    repository.close()


def test_save_track_upserts_instead_of_duplicating(tmp_path: Path) -> None:
    """Ayni track ikinci kez yazilinca satir artmaz, guncellenir."""
    repository = _repository(tmp_path)
    repository.save_track(_track(status="active"))
    repository.save_track(_track(status="closed"))

    tracks = repository.list_tracks()

    assert len(tracks) == 1
    assert tracks[0].status == "closed"
    repository.close()


def test_list_events_filters_by_type_and_track(tmp_path: Path) -> None:
    """DESIGN §6'daki /events sorgu parametreleri calisir."""
    repository = _repository(tmp_path)
    repository.save_event(_event("evt_0001", "object_entered", "trk_0001"))
    repository.save_event(_event("evt_0002", "track_lost", "trk_0001"))
    repository.save_event(_event("evt_0003", "object_entered", "trk_0002"))

    by_type = repository.list_events(event_type="object_entered")
    by_track = repository.list_events(track_id="trk_0001")

    assert {e.event_id for e in by_type} == {"evt_0001", "evt_0003"}
    assert {e.event_id for e in by_track} == {"evt_0001", "evt_0002"}
    repository.close()


def test_list_events_respects_limit(tmp_path: Path) -> None:
    """limit parametresi donen kayit sayisini sinirlar."""
    repository = _repository(tmp_path)
    for number in range(5):
        repository.save_event(_event(f"evt_{number:04d}"))

    assert len(repository.list_events(limit=2)) == 2
    repository.close()


def test_list_tracks_filters_by_status(tmp_path: Path) -> None:
    """Track'ler duruma gore filtrelenebilir."""
    repository = _repository(tmp_path)
    repository.save_track(_track("trk_0001", status="active"))
    repository.save_track(_track("trk_0002", status="closed"))

    assert [t.track_id for t in repository.list_tracks(status="closed")] == ["trk_0002"]
    repository.close()


def test_missing_records_return_none(tmp_path: Path) -> None:
    """Olmayan kayitlar icin None doner, istisna firlatilmaz."""
    repository = _repository(tmp_path)

    assert repository.get_event("evt_9999") is None
    assert repository.get_track("trk_9999") is None
    repository.close()


def test_max_event_number_supports_resuming_the_counter(tmp_path: Path) -> None:
    """Sayac devami icin en buyuk olay numarasi bulunur (ikinci kosuda catisma olmasin)."""
    repository = _repository(tmp_path)
    assert repository.max_event_number() == 0

    repository.save_event(_event("evt_0007"))
    repository.save_event(_event("evt_0042"))

    assert repository.max_event_number() == 42
    repository.close()


def test_context_manager_prepares_and_closes(tmp_path: Path) -> None:
    """with blogu semayi kurar ve cikista baglantiyi kapatir."""
    settings = Settings(storage={"database_path": str(tmp_path / "ctx.db")})

    with Repository(settings) as repository:
        repository.save_event(_event())
        assert len(repository.list_events()) == 1

    assert (tmp_path / "ctx.db").is_file()
