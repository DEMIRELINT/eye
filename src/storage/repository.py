"""Track ve Event kayitlarini SQLite'a yazip okuyan depo (repository) katmani.

Diger katmanlar sqlite3'u dogrudan kullanmaz; SQL sadece bu dosyada bulunur.
Boylece depolama teknolojisi degisirse (DESIGN §10: PostgreSQL v2'de
degerlendirilebilir) sadece burasi degisir.

NE KALICI, NE DEGIL (DESIGN §5): Event ve Track kalici yazilir. Detection
KALICI DEGILDIR - kisa omurludur ve bu dosyada tablosu yoktur; davranis analizi
icin gereken konum gecmisi Track.positions serisinde zaten korunur.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from types import TracebackType

from src.config import PROJECT_ROOT, Settings
from src.storage.schemas import Event, Track

# Semadaki alan adlariyla birebir ayni tutulur; bir alan degisirse burasi da degisir.
_CREATE_EVENTS = """
CREATE TABLE IF NOT EXISTS events (
    event_id       TEXT PRIMARY KEY,
    ts             TEXT NOT NULL,
    category       TEXT NOT NULL,
    type           TEXT NOT NULL,
    track_id       TEXT NOT NULL,
    zone_id        TEXT,
    payload        TEXT NOT NULL,
    description    TEXT NOT NULL,
    evidence_frame TEXT NOT NULL,
    evidence_hash  TEXT NOT NULL
)
"""

_CREATE_TRACKS = """
CREATE TABLE IF NOT EXISTS tracks (
    track_id      TEXT PRIMARY KEY,
    class         TEXT NOT NULL,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    status        TEXT NOT NULL,
    positions     TEXT NOT NULL,
    detection_ids TEXT NOT NULL
)
"""


class Repository:
    """SQLite veritabanina erisimin tek noktasi; diger katmanlar sqlite3'u dogrudan kullanmaz."""

    def __init__(self, settings: Settings) -> None:
        """Veritabani yolunu ayarlardan alir ve baglantiyi hazirlar."""
        path = Path(settings.storage.database_path)
        # Goreli yollar repo koküne gore cozulur (FileSource ile ayni davranis).
        self._path: Path = path if path.is_absolute() else PROJECT_ROOT / path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: ileride API ayri bir thread'den okuyabilsin.
        self._connection = sqlite3.connect(str(self._path), check_same_thread=False)
        self._connection.row_factory = sqlite3.Row

    @property
    def path(self) -> Path:
        """Veritabani dosyasinin cozulmus tam yolu."""
        return self._path

    def initialize_schema(self) -> None:
        """Tablolar yoksa olusturur (tracks, events); birden fazla kez cagrilabilir."""
        with self._connection:
            self._connection.execute(_CREATE_EVENTS)
            self._connection.execute(_CREATE_TRACKS)

    def save_track(self, track: Track) -> None:
        """Bir track kaydini ekler veya gunceller (track_id uzerinden UPSERT)."""
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO tracks (track_id, class, first_seen, last_seen, status,
                                    positions, detection_ids)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_id) DO UPDATE SET
                    class = excluded.class,
                    last_seen = excluded.last_seen,
                    status = excluded.status,
                    positions = excluded.positions,
                    detection_ids = excluded.detection_ids
                """,
                (
                    track.track_id,
                    track.object_class,
                    track.first_seen.isoformat(),
                    track.last_seen.isoformat(),
                    track.status,
                    json.dumps([[ts.isoformat(), cx, cy] for ts, cx, cy in track.positions]),
                    json.dumps(track.detection_ids),
                ),
            )

    def save_event(self, event: Event) -> None:
        """Bir olay kaydini ekler."""
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO events (event_id, ts, category, type, track_id, zone_id,
                                    payload, description, evidence_frame, evidence_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.ts.isoformat(),
                    event.category,
                    event.type,
                    event.track_id,
                    event.zone_id,
                    json.dumps(event.payload),
                    event.description,
                    event.evidence_frame,
                    event.evidence_hash,
                ),
            )

    def get_event(self, event_id: str) -> Event | None:
        """Tek bir olayi id ile getirir; yoksa None doner."""
        row = self._connection.execute(
            "SELECT * FROM events WHERE event_id = ?", (event_id,)
        ).fetchone()
        return _row_to_event(row) if row is not None else None

    def list_events(
        self,
        event_type: str | None = None,
        track_id: str | None = None,
        limit: int = 100,
    ) -> list[Event]:
        """Olaylari filtreleyerek listeler (DESIGN §6 /events sorgu parametreleri)."""
        query = "SELECT * FROM events"
        filters: list[str] = []
        params: list[object] = []

        if event_type is not None:
            filters.append("type = ?")
            params.append(event_type)
        if track_id is not None:
            filters.append("track_id = ?")
            params.append(track_id)
        if filters:
            query += " WHERE " + " AND ".join(filters)

        # En yeni olay basta: dashboard'un ve /events'in bekledigi sira.
        query += " ORDER BY ts DESC, event_id DESC LIMIT ?"
        params.append(limit)

        rows = self._connection.execute(query, params).fetchall()
        return [_row_to_event(row) for row in rows]

    def get_track(self, track_id: str) -> Track | None:
        """Tek bir track'i id ile getirir; yoksa None doner."""
        row = self._connection.execute(
            "SELECT * FROM tracks WHERE track_id = ?", (track_id,)
        ).fetchone()
        return _row_to_track(row) if row is not None else None

    def list_tracks(self, status: str | None = None) -> list[Track]:
        """Track'leri (istege bagli durum filtresiyle) listeler."""
        if status is None:
            rows = self._connection.execute(
                "SELECT * FROM tracks ORDER BY first_seen"
            ).fetchall()
        else:
            rows = self._connection.execute(
                "SELECT * FROM tracks WHERE status = ? ORDER BY first_seen", (status,)
            ).fetchall()
        return [_row_to_track(row) for row in rows]

    def max_event_number(self) -> int:
        """Kayitli en buyuk olay numarasini dondurur; kayit yoksa 0.

        Olay id'leri "evt_0089" bicimindedir. Yeni bir kosu sayaci sifirdan
        baslatirsa ikinci kosuda PRIMARY KEY catismasi olur; motor bu degerden
        devam eder.
        """
        rows = self._connection.execute("SELECT event_id FROM events").fetchall()
        numbers = [_event_number(row["event_id"]) for row in rows]
        return max(numbers, default=0)

    def close(self) -> None:
        """Veritabani baglantisini kapatir; birden fazla kez cagrilabilir."""
        self._connection.close()

    def __enter__(self) -> "Repository":
        """with blogu girisinde semayi hazirlar."""
        self.initialize_schema()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """with blogu cikisinda, hata olsa da baglantiyi kapatir."""
        self.close()


def _row_to_event(row: sqlite3.Row) -> Event:
    """events tablosundaki bir satiri Event nesnesine cevirir."""
    return Event(
        event_id=row["event_id"],
        ts=datetime.fromisoformat(row["ts"]),
        category=row["category"],
        type=row["type"],
        track_id=row["track_id"],
        zone_id=row["zone_id"],
        payload=json.loads(row["payload"]),
        description=row["description"],
        evidence_frame=row["evidence_frame"],
        evidence_hash=row["evidence_hash"],
    )


def _row_to_track(row: sqlite3.Row) -> Track:
    """tracks tablosundaki bir satiri Track nesnesine cevirir."""
    positions = [
        (datetime.fromisoformat(ts), float(cx), float(cy))
        for ts, cx, cy in json.loads(row["positions"])
    ]
    return Track(
        track_id=row["track_id"],
        object_class=row["class"],
        first_seen=datetime.fromisoformat(row["first_seen"]),
        last_seen=datetime.fromisoformat(row["last_seen"]),
        status=row["status"],
        positions=positions,
        detection_ids=json.loads(row["detection_ids"]),
    )


def _event_number(event_id: str) -> int:
    """"evt_0089" -> 89. Bicim bozuksa 0 doner."""
    _, _, digits = event_id.partition("_")
    return int(digits) if digits.isdigit() else 0
