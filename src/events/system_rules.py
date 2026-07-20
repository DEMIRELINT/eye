"""v1'in uc sistem kurali: object_entered, track_lost, track_recovered (DESIGN §4).

v1'de SADECE bu uc kural vardir. Davranissal kurallar (loitering, zone_entry,
line_crossing, ters yon, duran arac) v2 kapsamindadir ve buraya EKLENMEZ.

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.storage.schemas import Event, Track, TrackStatus

from src.events.rule import Rule


class ObjectEnteredRule(Rule):
    """Yeni bir track acildiginda "nesne alana girdi" olayi uretir."""

    @property
    def event_type(self) -> str:
        """Uretilen olay tipi."""
        return "object_entered"

    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track ilk kez goruldugunde Event uretir, aksi halde None doner."""
        # TODO: description Turkce yazilir, ornegin "Arac tespit edildi".
        pass


class TrackLostRule(Rule):
    """Bir track kayboldugunda "takip kayboldu" olayi uretir."""

    @property
    def event_type(self) -> str:
        """Uretilen olay tipi."""
        return "track_lost"

    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track durumu active -> lost gectiginde Event uretir, aksi halde None doner."""
        # TODO
        pass


class TrackRecoveredRule(Rule):
    """Kaybolan bir track ReID ile geri geldiginde "yeniden eslestirildi" olayi uretir."""

    @property
    def event_type(self) -> str:
        """Uretilen olay tipi."""
        return "track_recovered"

    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track durumu lost -> active gectiginde Event uretir, aksi halde None doner."""
        # TODO: demo senaryosunun ana ani (DESIGN §12.3) - ReID'nin canli kaniti.
        pass
