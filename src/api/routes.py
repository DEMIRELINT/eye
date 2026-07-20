"""DESIGN §6'daki API sozlesmesinin route tanimlari.

ISKELET: imzalar hazir, govdeler sonraki asamada doldurulacak.

NOT: /search?q= (dogal dil arama) v2 kapsamindadir ve burada YOKTUR.
"""

from fastapi import APIRouter, WebSocket

router = APIRouter()


@router.get("/health")
def health() -> dict:
    """Servisin ayakta olup olmadigini bildirir."""
    # TODO
    pass


@router.get("/stats")
def stats() -> dict:
    """Anlik FPS, gecikme, aktif takip sayisi ve uptime degerlerini dondurur."""
    # TODO (DESIGN §3): performans olcumu koda bastan gomulu olmali.
    pass


@router.get("/events")
def list_events(
    type: str | None = None,
    from_ts: str | None = None,
    to_ts: str | None = None,
    track_id: str | None = None,
) -> list[dict]:
    """Olaylari verilen filtrelere gore listeler."""
    # TODO
    pass


@router.get("/events/{event_id}")
def get_event(event_id: str) -> dict:
    """Tek bir olayin detayini (track gecmisi + kanit referansi) dondurur."""
    # TODO
    pass


@router.get("/tracks")
def list_tracks() -> list[dict]:
    """Aktif ve kapanmis takiplerin listesini dondurur."""
    # TODO
    pass


@router.get("/tracks/{track_id}")
def get_track(track_id: str) -> dict:
    """Tek bir takibin tum tespit gecmisini dondurur."""
    # TODO
    pass


@router.get("/evidence/{event_id}")
def get_evidence(event_id: str):
    """Olaya ait ham kanit karesini ve hash'ini dondurur."""
    # TODO: KESIN KURAL 2 - diskteki dosya ORIJINAL haliyle servis edilir,
    # uzerine cizim yapilmis bir versiyon kanit olarak dondurulmez.
    pass


@router.websocket("/live")
async def live(websocket: WebSocket) -> None:
    """Canli kareyi (bbox cizili) ve yeni olay bildirimlerini dashboard'a push eder."""
    # TODO: burada gonderilen goruntu UI icindir, bbox cizilebilir;
    # diskteki kanit karesiyle karistirilmamalidir.
    pass
