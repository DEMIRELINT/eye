"""Track ve Event kayitlarini SQLite'a yazip okuyan depo (repository) katmani.

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.config import Settings
from src.storage.schemas import Event, Track


class Repository:
    """SQLite veritabanina erisimin tek noktasi; diger katmanlar sqlite3'u dogrudan kullanmaz."""

    def __init__(self, settings: Settings) -> None:
        """Veritabani yolunu ayarlardan alir ve baglantiyi hazirlar."""
        # TODO: settings.storage.database_path ile sqlite3 baglantisi ac
        pass

    def initialize_schema(self) -> None:
        """Tablolar yoksa olusturur (tracks, events)."""
        # TODO: CREATE TABLE IF NOT EXISTS ... (DESIGN §5 alanlarina gore)
        pass

    def save_track(self, track: Track) -> None:
        """Bir track kaydini ekler veya gunceller."""
        # TODO
        pass

    def save_event(self, event: Event) -> None:
        """Bir olay kaydini ekler."""
        # TODO
        pass

    def get_event(self, event_id: str) -> Event | None:
        """Tek bir olayi id ile getirir; yoksa None doner."""
        # TODO
        pass

    def list_events(
        self,
        event_type: str | None = None,
        track_id: str | None = None,
        limit: int = 100,
    ) -> list[Event]:
        """Olaylari filtreleyerek listeler (DESIGN §6 /events sorgu parametreleri)."""
        # TODO
        pass

    def get_track(self, track_id: str) -> Track | None:
        """Tek bir track'i id ile getirir; yoksa None doner."""
        # TODO
        pass

    def list_tracks(self, status: str | None = None) -> list[Track]:
        """Track'leri (istege bagli durum filtresiyle) listeler."""
        # TODO
        pass

    def close(self) -> None:
        """Veritabani baglantisini kapatir."""
        # TODO
        pass
