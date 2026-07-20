"""v1'in uc sistem kurali: object_entered, track_lost, track_recovered (DESIGN §4).

v1'de SADECE bu uc kural vardir. Davranissal kurallar (loitering, zone_entry,
line_crossing, ters yon, duran arac) v2 kapsamindadir ve buraya EKLENMEZ.

Her kural bagimsiz bir tak-cikar birimdir: motor cekirdeginden, birbirinden,
dosya sisteminden ve olay sayacindan habersizdir. Kural olayin ANLAMINI uretir
(tip, zaman, Turkce aciklama); kimlik (event_id) ve kanit karesi bilgisini
motor damgalar - bkz. src/events/engine.py.
"""

from src.storage.schemas import Event, Track, TrackStatus

from src.events.rule import Rule

# Kullaniciya gorunen metinler Turkce (CLAUDE.md Konvansiyonlar).
CLASS_NAMES_TR = {
    "person": "Kisi",
    "vehicle": "Arac",
    "bicycle": "Bisiklet",
}


def _class_label(track: Track) -> str:
    """Track'in sinifini Turkce ada cevirir; bilinmeyen sinif aynen yazilir."""
    return CLASS_NAMES_TR.get(track.object_class, track.object_class)


def _build_event(track: Track, event_type: str, description: str) -> Event:
    """Kural ciktisi icin Event kurar; v1 sabitlerini tek yerde kilitler.

    event_id ve kanit alanlari BILEREK bos birakilir: onlari motor damgalar
    (kural, sayac ve dosya sistemi hakkinda hicbir sey bilmemeli).
    """
    return Event(
        event_id="",
        # Zaman kare zamanindan gelir, motorun duvar saatinden degil.
        ts=track.last_seen,
        # DESIGN §5: v1'de category her zaman "system", payload bos, zone_id yok.
        # "behavioral", dolu payload ve zone_id v2 kapsamindadir.
        category="system",
        payload={},
        zone_id=None,
        type=event_type,
        track_id=track.track_id,
        description=description,
        evidence_frame="",
        evidence_hash="",
    )


class ObjectEnteredRule(Rule):
    """Yeni bir track acildiginda "nesne alana girdi" olayi uretir."""

    @property
    def event_type(self) -> str:
        """Uretilen olay tipi."""
        return "object_entered"

    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track ilk kez goruldugunde Event uretir, aksi halde None doner."""
        # previous_status None ise bu track daha once hic gorulmemistir.
        if previous_status is not None:
            return None
        return _build_event(track, self.event_type, f"{_class_label(track)} tespit edildi")


class TrackLostRule(Rule):
    """Bir track kayboldugunda "takip kayboldu" olayi uretir."""

    @property
    def event_type(self) -> str:
        """Uretilen olay tipi."""
        return "track_lost"

    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track durumu active -> lost gectiginde Event uretir, aksi halde None doner."""
        if previous_status != "active" or track.status != "lost":
            return None
        return _build_event(track, self.event_type, f"{_class_label(track)} takibi kayboldu")


class TrackRecoveredRule(Rule):
    """Kaybolan bir track ReID ile geri geldiginde "yeniden eslestirildi" olayi uretir."""

    @property
    def event_type(self) -> str:
        """Uretilen olay tipi."""
        return "track_recovered"

    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track durumu lost -> active gectiginde Event uretir, aksi halde None doner."""
        # Demo senaryosunun ana ani (DESIGN §12.3): ayni ID geri geldi.
        if previous_status != "lost" or track.status != "active":
            return None
        return _build_event(track, self.event_type, f"{_class_label(track)} yeniden eslesti")
