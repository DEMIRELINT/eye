"""Tum olay kurallarinin implemente ettigi ortak arayuz (DESIGN §4 Event Engine).

SOZLESME: bir kural, bir track'in guncel durumunu alir ve ya bir Event uretir
ya da None doner. Kurallar birbirinden ve motor cekirdeginden bagimsizdir -
tak-cikar birimlerdir.

GENISLEME YOLU (v2): davranissal kurallar (loitering, sanal bolge giris/cikisi,
cizgi ihlali, ters yon, duran arac) SADECE yeni bir Rule sinifi eklenerek gelir;
motor cekirdegi, veri semasi ve API DEGISMEZ. v1'de bu kurallardan hicbiri
yazilmaz (kapsam kurali, DESIGN §2).
"""

from abc import ABC, abstractmethod

from src.storage.schemas import Event, Track, TrackStatus


class Rule(ABC):
    """Track durumunu degerlendirip Event ureten (veya uretmeyen) kural arayuzu."""

    @property
    @abstractmethod
    def event_type(self) -> str:
        """Bu kuralin urettigi olay tipi (ornegin "object_entered")."""
        ...

    @abstractmethod
    def evaluate(self, track: Track, previous_status: TrackStatus | None) -> Event | None:
        """Track'i degerlendirir; kural tetiklendiyse Event, tetiklenmediyse None doner.

        previous_status, track'in bir onceki dongudeki durumudur; track yeni
        acildiysa None gelir.
        """
        ...
