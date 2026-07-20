"""Kaynak-bagimsiz kare saglayici arayuzu (DESIGN §4 FrameSource).

Bu arayuzun amaci: kaynak degisince (dosya -> RTSP) sagdaki katmanlarin
haberdar olmamasi. Yeni bir kaynak eklemek, bu sinifi implemente eden yeni
bir sinif yazmak demektir; diger katmanlar degismez.

v2'de gelecek DroneStreamSource de ayni arayuzu implemente edecek - burada
implementasyonu YAZILMAZ (kapsam kurali, DESIGN §2).
"""

from abc import ABC, abstractmethod
from typing import Any

# OpenCV'den okunan ham kare (numpy dizisi). Burada Any birakiliyor ki
# ust katmanlar numpy'a bagimli olmasin.
Frame = Any


class FrameSource(ABC):
    """Video kaynagindan tek tek kare saglayan soyut arayuz."""

    @abstractmethod
    def open(self) -> None:
        """Kaynagi acar; acilamazsa hata firlatir."""
        ...

    @abstractmethod
    def read(self) -> Frame | None:
        """Siradaki kareyi dondurur; kaynak bittiyse veya kare gelmezse None doner."""
        ...

    @abstractmethod
    def close(self) -> None:
        """Kaynagi kapatir ve kaynaklari serbest birakir."""
        ...

    @property
    @abstractmethod
    def is_open(self) -> bool:
        """Kaynak su an acik ve okunabilir durumda mi."""
        ...
