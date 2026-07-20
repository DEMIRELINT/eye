"""Kural tabanli olay motorunun cekirdegi (DESIGN §4).

Cekirdegin isi sadece sudur: kayitli kurallari sirayla calistirmak, tetiklenen
kurallar icin kanit karesini kaydedip Event'i kalici hale getirmek. Yeni kural
eklemek bu dosyayi DEGISTIRMEZ.

Bu dosyada HICBIR kural adi gecmez - kural listesi disaridan enjekte edilir.
DESIGN §4'teki "yeni kural = yeni sinif, motor degismez" iddiasi budur ve
tests/test_events.py icindeki test_engine_runs_injected_unknown_rule bunu kilitler.
"""

import hashlib
from datetime import datetime
from pathlib import Path

import cv2

from src.config import PROJECT_ROOT, Settings
from src.events.rule import Rule
from src.ingest.frame_source import Frame
from src.storage.repository import Repository
from src.storage.schemas import Event, Track, TrackStatus


class EventEngine:
    """Track guncellemelerini kayitli kurallardan gecirir ve olusan Event'leri kaydeder."""

    def __init__(self, settings: Settings, repository: Repository, rules: list[Rule]) -> None:
        """Kural listesini ve depoyu alir; kurallarin sirasi degerlendirme sirasidir."""
        self._settings = settings
        self._repository = repository
        self._rules = rules
        # track_id -> bir onceki dongudeki durum. Kurallarin gordugu "gecis"
        # bilgisi buradan gelir; yeni track icin None gecirilir.
        self._previous_status: dict[str, TrackStatus] = {}
        # Olay numarasi DB'deki en buyukten devam eder ki ikinci kosu
        # evt_0001'i tekrar yazmaya calisip PRIMARY KEY hatasi vermesin.
        self._event_counter = repository.max_event_number()

        evidence_dir = Path(settings.storage.evidence_dir)
        self._evidence_dir = (
            evidence_dir if evidence_dir.is_absolute() else PROJECT_ROOT / evidence_dir
        )

    def process(self, tracks: list[Track], frame: Frame) -> list[Event]:
        """Guncel track'leri tum kurallardan gecirir ve uretilen Event listesini dondurur.

        DIKKAT (KESIN KURAL 2): buraya verilen `frame` CIZIMSIZ ham kare olmalidir;
        kanit karesi bu goruntuden yazilir. Cagiran taraf kutu cizmeden once
        cagirmalidir (bkz. scripts/play_source.py).
        """
        events: list[Event] = []
        # Defter dongunun SONUNDA guncellenir: ayni karede birden fazla kural
        # ayni gecisi gorebilsin.
        next_status: dict[str, TrackStatus] = {}

        for track in tracks:
            previous = self._previous_status.get(track.track_id)

            for rule in self._rules:
                event = rule.evaluate(track, previous)
                if event is None:
                    continue
                events.append(self._persist(event, frame))

            # Track yazma (kullanici karari): her karede degil, SADECE durum
            # degistiginde ve kapanista. Kapanista positions serisi tamamlanmistir.
            if previous != track.status:
                self._repository.save_track(track)

            if track.status == "closed":
                # Kapanan track defterden duser; tracker da onu bir daha dondurmez.
                self._previous_status.pop(track.track_id, None)
            else:
                next_status[track.track_id] = track.status

        self._previous_status.update(next_status)
        return events

    def save_evidence_frame(self, frame: Frame, event_id: str) -> tuple[str, str]:
        """Kanit karesini diske yazar; (dosya_yolu, sha256_hash) ciftini dondurur.

        KESIN KURAL 2: bu kare HAM haliyle kaydedilir, uzerine bbox veya baska
        hicbir cizim YAPILMAZ. Cizimli goruntu sadece dashboard'a giden akista
        bulunur. Hash, diske yazilan dosyanin baytlarindan hesaplanir - yani
        kayittaki hash gercekten o dosyayi dogrular.
        """
        # DESIGN §5 ornegindeki duzen: frames/cam-01/2026-07-13/143207114.jpg
        now = datetime.now()
        directory = self._evidence_dir / self._settings.camera.camera_id / now.strftime("%Y-%m-%d")
        directory.mkdir(parents=True, exist_ok=True)

        # Ayni milisaniyede iki olay olabilir; event_id benzersizligi garanti eder.
        path = directory / f"{now.strftime('%H%M%S%f')[:9]}_{event_id}.jpg"
        if not cv2.imwrite(str(path), frame):
            raise RuntimeError(f"Kanit karesi yazilamadi: {path}")

        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        # Kanit dizini repo icindeyse yol goreli tutulur (kayit makineden
        # bagimsiz olsun); disaridaysa (ornegin testlerdeki tmp dizini veya
        # ayri bir diskteki depolama) mutlak yol yazilir.
        stored = path.relative_to(PROJECT_ROOT).as_posix() if path.is_relative_to(PROJECT_ROOT) else str(path)
        return stored, f"sha256:{digest}"

    def _persist(self, event: Event, frame: Frame) -> Event:
        """Kuraldan gelen olaya kimlik ve kanit damgalayip veritabanina yazar."""
        self._event_counter += 1
        # DESIGN §5 ornegiyle ayni format: evt_0089
        event_id = f"evt_{self._event_counter:04d}"

        evidence_frame, evidence_hash = self.save_evidence_frame(frame, event_id)
        stamped = event.model_copy(
            update={
                "event_id": event_id,
                "evidence_frame": evidence_frame,
                "evidence_hash": evidence_hash,
            }
        )
        self._repository.save_event(stamped)
        return stamped
