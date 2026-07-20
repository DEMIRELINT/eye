"""FileSource'un video dosyasini acabildigini, kare okuyabildigini ve dosya
bitince temiz durabildigini dogrular.

Testler data/sample.mp4'e BAGIMLI DEGILDIR (o dosya gitignore'da, temiz klonda
yoktur): her test kendi sentetik videosunu tmp_path icinde uretir.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

from src.config import Settings
from src.ingest.file_source import FileSource

FRAME_WIDTH = 64
FRAME_HEIGHT = 48
FRAME_COUNT = 5
VIDEO_FPS = 10.0


def _write_test_video(path: Path, frame_count: int = FRAME_COUNT) -> None:
    """tmp dizinine kucuk bir test videosu yazar; codec yoksa testi atlar."""
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, VIDEO_FPS, (FRAME_WIDTH, FRAME_HEIGHT))
    if not writer.isOpened():
        pytest.skip("Bu ortamda mp4v codec'i yok; sentetik test videosu uretilemedi.")

    for index in range(frame_count):
        # Her kare farkli tonda olsun ki gercekten farkli kareler okundugu gorulebilsin.
        frame = np.full((FRAME_HEIGHT, FRAME_WIDTH, 3), (index + 1) * 20, dtype=np.uint8)
        writer.write(frame)
    writer.release()


def _settings_for(path: Path) -> Settings:
    """Verilen video yolunu kaynak gosteren ayar nesnesi uretir."""
    # get_settings() onbellegine dokunmadan, dogrudan ornek olusturuluyor.
    return Settings(camera={"source": str(path)})


def test_open_succeeds_for_existing_video(tmp_path: Path) -> None:
    """Var olan bir video acilir ve is_open True olur."""
    video = tmp_path / "test.mp4"
    _write_test_video(video)

    source = FileSource(_settings_for(video))
    source.open()

    assert source.is_open is True
    source.close()


def test_read_returns_frames(tmp_path: Path) -> None:
    """Okunan ilk kare None degildir ve beklenen boyuttadir."""
    video = tmp_path / "test.mp4"
    _write_test_video(video)

    with FileSource(_settings_for(video)) as source:
        frame = source.read()

        assert frame is not None
        assert frame.shape[:2] == (FRAME_HEIGHT, FRAME_WIDTH)
        assert source.frame_index == 1


def test_read_returns_none_at_end_of_file(tmp_path: Path) -> None:
    """Dosya bitince read() istisna firlatmadan None doner."""
    video = tmp_path / "test.mp4"
    _write_test_video(video, frame_count=FRAME_COUNT)

    with FileSource(_settings_for(video)) as source:
        read_count = 0
        while source.read() is not None:
            read_count += 1
            # Bozuk bir dosyada sonsuz donguye girmeyelim.
            assert read_count <= FRAME_COUNT + 1

        assert read_count == FRAME_COUNT
        assert source.read() is None


def test_open_raises_for_missing_file(tmp_path: Path) -> None:
    """Olmayan bir dosya icin open() FileNotFoundError firlatir."""
    source = FileSource(_settings_for(tmp_path / "yok.mp4"))

    with pytest.raises(FileNotFoundError):
        source.open()


def test_close_is_idempotent(tmp_path: Path) -> None:
    """close() birden fazla kez cagrilabilir; sonrasinda kaynak kapalidir."""
    video = tmp_path / "test.mp4"
    _write_test_video(video)

    source = FileSource(_settings_for(video))
    source.open()
    source.close()
    source.close()

    assert source.is_open is False
    assert source.read() is None
