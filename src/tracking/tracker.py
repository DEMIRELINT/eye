"""BoT-SORT tracker sarmalayicisi (DESIGN §4).

Bu katman disariya SADECE src.storage.schemas.Track dondurur; Ultralytics'in
STrack nesneleri bu dosyanin disina cikmaz (CLAUDE.md KESIN KURAL 3).
Girdi olarak da Detection semasi alinir - detector katmanindan hicbir sey
import edilmez.

NEDEN kendi girdimizi uretiyoruz: Ultralytics'in model.track() yolu tespit ve
takibi tek cagrida birlestirir; bu, 02 ve 03 katmanlarini birbirine yapistirir.
BOTSORT.update() "Results benzeri" bir nesne kabul ettigi icin kendi
Detection listemizden bu nesneyi uretip katman ayrimini koruyoruz.

ReID NOTU: botsort.yaml'daki varsayilan model="auto", ReID vektorlerini YOLO
backbone'unun ara katmanindan bekler. Biz kendi tespitlerimizi besledigimiz icin
o vektorler yoktur ve Ultralytics ReID'i SESSIZCE devre disi birakir
(bkz. byte_tracker.py:_input_for). Bu yuzden settings.tracking.reid_model ile
gercek bir agirlik veriyoruz; ancak o zaman with_reid=true bir sey ifade eder.
"""

from datetime import datetime
from typing import Any

import numpy as np

from src.config import Settings
from src.ingest.frame_source import Frame
from src.storage.schemas import Detection, Track, TrackPosition, TrackStatus


class _TrackerInput:
    """BOTSORT.update()'in bekledigi "Results benzeri" arayuzun asgari karsiligi.

    Ultralytics bu nesneden sadece conf/cls/xywh/xyxy okur, len() alir ve
    boolean maske ile dilimler (yuksek/dusuk guven ayrimi icin).
    """

    def __init__(self, xywh: np.ndarray, conf: np.ndarray, cls: np.ndarray) -> None:
        """Merkez-tabanli xywh, guven ve sinif indeksi dizilerini saklar."""
        self.xywh = xywh
        self.conf = conf
        self.cls = cls

    @property
    def xyxy(self) -> np.ndarray:
        """Kutulari kosegen (x1, y1, x2, y2) formatinda dondurur (GMC bu formati okur)."""
        if len(self.xywh) == 0:
            return self.xywh.reshape(0, 4)
        half = self.xywh[:, 2:4] / 2.0
        return np.concatenate([self.xywh[:, :2] - half, self.xywh[:, :2] + half], axis=1)

    def __len__(self) -> int:
        """Kutu sayisi."""
        return len(self.xywh)

    def __getitem__(self, mask: np.ndarray) -> "_TrackerInput":
        """Boolean maske ile dilimlenmis yeni bir girdi dondurur."""
        return _TrackerInput(self.xywh[mask], self.conf[mask], self.cls[mask])


class _TrackRecord:
    """Tek bir track icin, Ultralytics'in tutmadigi bilgilerin defteri.

    BoT-SORT kutu ve ID uretir ama zaman damgasi, pozisyon serisi ve hangi
    Detection'lardan olustugu bilgisini tutmaz - onlar burada birikir.
    """

    def __init__(self, object_class: str, seen_at: datetime) -> None:
        """Track ilk goruldugunde defter kaydini acar."""
        self.object_class = object_class
        self.first_seen = seen_at
        self.last_seen = seen_at
        self.positions: list[TrackPosition] = []
        self.detection_ids: list[str] = []
        self.last_sample_ts: datetime | None = None
        self.status: TrackStatus = "active"
        # Bu karedeki merkez nokta: sample_positions() ornekleme sirasi
        # geldiginde bunu positions'a yazar, gelmediyse atar.
        self.pending_position: TrackPosition | None = None


class Tracker:
    """Detection'lara kalici track ID atar ve Track kayitlarini gunceller."""

    def __init__(self, settings: Settings) -> None:
        """Tracker ayarlarini (with_reid, gmc_method, reid_model) config'den alir."""
        self._settings = settings
        self._records: dict[int, _TrackRecord] = {}
        # Sinif adi -> BoT-SORT'un bekledigi int indeks. Ilk gorusde atanir;
        # boylece detector katmanindan sinif listesi import etmemize gerek kalmaz.
        self._class_indices: dict[str, int] = {}
        self._class_names: dict[int, str] = {}
        self._botsort: Any = None
        # Ornekleme araligi: DESIGN §5 geregi pozisyonlar her karede DEGIL,
        # config'deki frekansta orneklenir.
        self._sample_interval_s = 1.0 / settings.storage.position_sample_hz

    def load(self) -> None:
        """BoT-SORT'u yapilandirip kurar; ikinci cagrida bir sey yapmaz.

        Esikler Ultralytics'in paketlenmis botsort.yaml'indan gelir; uzerine
        SADECE bu projenin ayarlari yazilir (KESIN KURAL 4).
        ReID acikken ilk calistirmada reid_model agirligi internetten inebilir.
        """
        if self._botsort is not None:
            return

        # Import burada: hizli testler torch/ultralytics yuklemek zorunda kalmasin.
        from ultralytics.trackers.bot_sort import BOTSORT
        from ultralytics.utils import YAML, IterableSimpleNamespace
        from ultralytics.utils.checks import check_yaml

        tracking = self._settings.tracking
        args = IterableSimpleNamespace(**YAML.load(check_yaml(tracking.tracker_config)))
        # Kamera sabit: hareket kompanzasyonu kapali (DESIGN §4).
        args.gmc_method = tracking.gmc_method
        args.with_reid = tracking.with_reid
        args.model = tracking.reid_model
        args.device = self._settings.detection.device
        # ReID'i IoU kapisinin arkasindan cikarir (DESIGN §10).
        args.proximity_thresh = tracking.proximity_thresh
        # None ise Ultralytics'in kendi varsayilanina dokunulmaz.
        if tracking.appearance_thresh is not None:
            args.appearance_thresh = tracking.appearance_thresh

        if tracking.with_reid:
            print(f"ReID acik, kodlayici yukleniyor: {tracking.reid_model} (ilk seferde inebilir)")
        self._botsort = BOTSORT(args)

    def update(self, detections: list[Detection], frame: Frame) -> list[Track]:
        """Yeni tespitlerle track'leri gunceller ve guncel track listesini dondurur.

        Donen liste aktif ve kaybolmus track'leri, artik bu karede kapanan
        track'leri de bir kez icerir; kapanan track sonrasinda defterden duser.
        """
        if self._botsort is None:
            self.load()

        self._botsort.update(self._build_input(detections), frame)

        frame_ts = detections[0].frame_ts if detections else None
        closed_ids = self._sync_records(detections, frame_ts)
        tracks = [self._to_track(track_id) for track_id in self._records]
        self.sample_positions(tracks)

        # Kapanan track son halini bir kez dondurur, sonra defterden dusurulur ki
        # uzun kosuda bellek ve donus listesi sinirsiz buyumesin.
        for track_id in closed_ids:
            del self._records[track_id]

        return tracks

    def sample_positions(self, tracks: list[Track]) -> None:
        """Track merkez noktalarini config'deki frekansta ornekleyip positions serisine ekler.

        DESIGN §5: pozisyonlar her karede DEGIL ~1-2 Hz'e dusurulerek saklanir.
        Burada SADECE (ts, cx, cy) biriktirilir; hiz/yon/bekleme suresi gibi
        turetilmis hicbir deger hesaplanmaz - onlar sorgu aninda hesaplanir.
        """
        for track in tracks:
            record = self._records.get(_numeric_id(track.track_id))
            if record is None:
                continue

            pending = record.pending_position
            record.pending_position = None
            if pending is not None and self._should_sample(record, pending[0]):
                record.positions.append(pending)
                record.last_sample_ts = pending[0]

            track.positions = list(record.positions)

    # --- ic yardimcilar ---------------------------------------------------

    def _build_input(self, detections: list[Detection]) -> _TrackerInput:
        """Detection listesini BoT-SORT'un okuyabilecegi dizilere cevirir."""
        if not detections:
            empty = np.zeros((0, 4), dtype=np.float32)
            return _TrackerInput(empty, np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32))

        # Semadaki bbox sol-ust kose referansli [x, y, w, h]; BoT-SORT merkez
        # referansli xywh bekler.
        xywh = np.array(
            [[x + w / 2.0, y + h / 2.0, w, h] for x, y, w, h in (d.bbox for d in detections)],
            dtype=np.float32,
        )
        conf = np.array([d.confidence for d in detections], dtype=np.float32)
        cls = np.array([self._class_index(d.object_class) for d in detections], dtype=np.float32)
        return _TrackerInput(xywh, conf, cls)

    def _class_index(self, object_class: str) -> int:
        """Sinif adina kalici bir int indeks verir (ilk gorusde atanir)."""
        if object_class not in self._class_indices:
            index = len(self._class_indices)
            self._class_indices[object_class] = index
            self._class_names[index] = object_class
        return self._class_indices[object_class]

    def _sync_records(self, detections: list[Detection], frame_ts: datetime | None) -> list[int]:
        """BoT-SORT'un ic durumunu deftere yansitir; bu karede kapananlarin id'sini dondurur.

        Durum eslemesi: tracked -> active, lost -> lost, removed -> closed.
        """
        botsort = self._botsort
        seen: set[int] = set()
        closed_ids: list[int] = []

        for stracks, status in (
            (botsort.tracked_stracks, "active"),
            (botsort.lost_stracks, "lost"),
            (botsort.removed_stracks, "closed"),
        ):
            for strack in stracks:
                if status == "active" and not strack.is_activated:
                    continue

                track_id = int(strack.track_id)
                if track_id in seen:
                    continue
                seen.add(track_id)

                record = self._records.get(track_id)
                if record is None:
                    # Defterde olmayan bir track'i sadece yeni bir tespitle acariz.
                    # Kapanan track zaten onceki karede dondurulup dusurulmustur.
                    if status == "closed" or frame_ts is None:
                        continue
                    record = _TrackRecord(self._class_name(strack), frame_ts)
                    self._records[track_id] = record

                record.status = status
                if status == "closed":
                    closed_ids.append(track_id)
                    continue

                if status == "active":
                    self._record_active(record, strack, detections, frame_ts)

        return closed_ids

    def _record_active(
        self,
        record: _TrackRecord,
        strack: Any,
        detections: list[Detection],
        frame_ts: datetime | None,
    ) -> None:
        """Aktif bir track icin son gorulme, detection id ve pozisyon ornegini isler."""
        if frame_ts is None:
            return

        record.last_seen = frame_ts
        record.object_class = self._class_name(strack)

        # strack.idx, bu karede besledigimiz detections listesindeki sirayi tutar.
        index = int(strack.idx)
        if 0 <= index < len(detections):
            detection_id = detections[index].detection_id
            if detection_id not in record.detection_ids:
                record.detection_ids.append(detection_id)

        # Merkez nokta hesaplanir ama seriye yazma karari sample_positions()'a ait.
        x1, y1, x2, y2 = (float(value) for value in strack.xyxy)
        record.pending_position = (frame_ts, (x1 + x2) / 2.0, (y1 + y2) / 2.0)

    def _should_sample(self, record: _TrackRecord, frame_ts: datetime) -> bool:
        """Son ornekten bu yana yeterli sure gectiyse True doner."""
        if record.last_sample_ts is None:
            return True
        return (frame_ts - record.last_sample_ts).total_seconds() >= self._sample_interval_s

    def _class_name(self, strack: Any) -> str:
        """STrack'in int sinif indeksini geri sinif adina cevirir."""
        return self._class_names.get(int(strack.cls), "unknown")

    def _to_track(self, track_id: int) -> Track:
        """Defter kaydini semadaki Track nesnesine cevirir."""
        record = self._records[track_id]
        return Track(
            # DESIGN §5 ornegiyle ayni format: trk_0231
            track_id=f"trk_{track_id:04d}",
            object_class=record.object_class,
            first_seen=record.first_seen,
            last_seen=record.last_seen,
            status=record.status,
            positions=list(record.positions),
            detection_ids=list(record.detection_ids),
        )


def _numeric_id(track_id: str) -> int:
    """"trk_0231" -> 231. Bicim bozuksa -1 doner (eslesme bulunamaz)."""
    _, _, digits = track_id.partition("_")
    return int(digits) if digits.isdigit() else -1
