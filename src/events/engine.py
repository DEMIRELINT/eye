"""Kural tabanli olay motorunun cekirdegi (DESIGN §4).

Cekirdegin isi sadece sudur: kayitli kurallari sirayla calistirmak, tetiklenen
kurallar icin kanit karesini kaydedip Event'i kalici hale getirmek. Yeni kural
eklemek bu dosyayi DEGISTIRMEZ.

ISKELET: govdeler sonraki asamada doldurulacak.
"""

from src.config import Settings
from src.events.rule import Rule
from src.ingest.frame_source import Frame
from src.storage.repository import Repository
from src.storage.schemas import Event, Track


class EventEngine:
    """Track guncellemelerini kayitli kurallardan gecirir ve olusan Event'leri kaydeder."""

    def __init__(self, settings: Settings, repository: Repository, rules: list[Rule]) -> None:
        """Kural listesini ve depoyu alir; kurallarin sirasi degerlendirme sirasidir."""
        # TODO
        pass

    def process(self, tracks: list[Track], frame: Frame) -> list[Event]:
        """Guncel track'leri tum kurallardan gecirir ve uretilen Event listesini dondurur."""
        # TODO: her track icin onceki durumu bul, her kurali calistir,
        # None olmayan sonuclari topla, kanit karesini kaydet, repository'ye yaz.
        pass

    def save_evidence_frame(self, frame: Frame, event_id: str) -> tuple[str, str]:
        """Kanit karesini diske yazar; (dosya_yolu, sha256_hash) ciftini dondurur."""
        # TODO: KESIN KURAL 2 - bu kare HAM haliyle kaydedilir, uzerine bbox veya
        # baska hicbir cizim YAPILMAZ. Cizimli goruntu sadece dashboard'a giden
        # akista bulunur. Kaydedilen dosyanin SHA-256'si hesaplanip
        # "sha256:..." formatinda dondurulur.
        pass
