"""DESIGN §5'teki uc seviyeli veri modelini (detection / track / event) tanimlar.

Bu dosya iskelet DEGIL, gercek koddur: katmanlar birbirinin ic yapisini import
etmez, sadece buradaki semalar uzerinden konusur (CLAUDE.md KESIN KURAL 3).
Bir alani degistirmek, tum katmanlarin sozlesmesini degistirmek demektir -
once docs/DESIGN.md §5 guncellenir.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# bbox: [x, y, genislik, yukseklik] - piksel, sol-ust kose referansli (DESIGN §5)
BoundingBox = tuple[int, int, int, int]

# Track'in ornekleme anindaki merkez noktasi: [ts, cx, cy] uclusu.
# JSON'da duz bir dizi oldugu icin burada da tuple olarak tutulur.
TrackPosition = tuple[datetime, float, float]

TrackStatus = Literal["active", "lost", "closed"]
EventCategory = Literal["system", "behavioral"]


class Detection(BaseModel):
    """Tek bir karede tespit edilen tek bir nesne (yuksek hacim, islem ici)."""

    # JSON'da alan adi "class"; Python'da anahtar kelime oldugu icin object_class
    # kullanip alias ile sozlesmeyi koruyoruz.
    model_config = ConfigDict(populate_by_name=True)

    detection_id: str
    frame_ts: datetime
    camera_id: str
    object_class: str = Field(alias="class")
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox


class Track(BaseModel):
    """Zaman icinde birlestirilmis kalici nesne kimligi (tracker ciktisi)."""

    # DESIGN §5 TASARIM ILKESI: turetilemeyecek ham veri saklanir, turetilebilen
    # sorgu aninda hesaplanir. Bu yuzden speed / direction / dwell_time gibi
    # alanlar BILINCLI OLARAK YOKTUR - hepsi positions serisinden hesaplanabilir.
    # Eksik sanip eklemeyin.

    model_config = ConfigDict(populate_by_name=True)

    track_id: str
    object_class: str = Field(alias="class")
    first_seen: datetime
    last_seen: datetime
    status: TrackStatus
    positions: list[TrackPosition] = Field(default_factory=list)
    detection_ids: list[str] = Field(default_factory=list)


class Event(BaseModel):
    """Insan-okur olay kaydi (dusuk hacim, dashboard'un gosterdigi seviye)."""

    event_id: str
    ts: datetime

    # v1'de her zaman "system"; "behavioral" v2 icin rezerve (DESIGN §5).
    category: EventCategory = "system"

    # ACIK UCLU string, kapali enum DEGIL: v2 kurallari yeni tipler ekleyecek,
    # sema degismeyecek. v1 degerleri:
    # object_entered | track_lost | track_recovered
    type: str

    track_id: str

    # v1'de her zaman None; sanal bolge/cizgi tanimlari v2'de gelir (DESIGN §5).
    zone_id: str | None = None

    # Kurala ozgu ek veri. v1'de her zaman bos {}.
    payload: dict = Field(default_factory=dict)

    # Kullaniciya gorunen metin - Turkce yazilir (dashboard dili Turkce).
    description: str

    # Kanit karesinin disk yolu. Bu kare UZERINE HICBIR ZAMAN CIZIM YAPILMAZ
    # (CLAUDE.md KESIN KURAL 2) - bbox'li goruntu sadece UI akisinda bulunur.
    evidence_frame: str

    # Yukaridaki dosyanin SHA-256 hash'i, "sha256:..." formatinda.
    evidence_hash: str
