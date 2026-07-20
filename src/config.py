"""Tum ayarlari config.yaml + .env dosyalarindan okur; kodda hicbir ayar hardcode edilmez.

DESIGN §9.3 ve CLAUDE.md KESIN KURAL 4 geregi: model adi, confidence esigi,
kamera kaynagi gibi degerler her zaman buradan gelir. Bir modulun icine sabit
deger yazmak yerine `get_settings()` cagirilir.

Yukleme sirasi (sonraki oncekini ezer):
    1. Bu dosyadaki varsayilanlar
    2. config.yaml
    3. .env  (EYE_ oneki, ic ice alanlar icin cift alt cizgi: EYE_CAMERA__SOURCE)
    4. Ortam degiskenleri
"""

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

# Repo koku: bu dosya src/config.py oldugu icin iki seviye yukarisi.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = PROJECT_ROOT / "config.yaml"
ENV_FILE = PROJECT_ROOT / ".env"


class CameraSettings(BaseModel):
    """Kare kaynagi ayarlari - video dosyasi veya RTSP akisi."""

    source: str = "data/sample.mp4"
    camera_id: str = "cam-01"
    reconnect_delay_s: float = 3.0


class DetectionSettings(BaseModel):
    """YOLO11n tespit ayarlari."""

    model_name: str = "yolo11n.pt"
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    # Ultralytics'e aynen gecirilir: "cpu" | "cuda" | "auto" (bos birakilirsa Ultralytics secer).
    # Cihaz secimi de bir ayardir - koda yazilmaz (KESIN KURAL 4).
    device: str = "cpu"
    classes_of_interest: list[str] = Field(
        default_factory=lambda: ["person", "car", "truck", "bus", "bicycle", "motorcycle"]
    )

    # pydantic varsayilan olarak "model_" ile baslayan alan adlarini korumali sayar;
    # model_name kullanabilmek icin bu korumayi kapatiyoruz.
    model_config = {"protected_namespaces": ()}


class TrackingSettings(BaseModel):
    """BoT-SORT takip ayarlari (DESIGN §4)."""

    tracker_config: str = "botsort.yaml"
    with_reid: bool = True
    gmc_method: str = "none"
    # ReID kodlayicisi icin agirlik. botsort.yaml'in varsayilani olan "auto",
    # gorunum vektorlerini YOLO backbone'undan bekler; biz kendi tespitlerimizi
    # besledigimiz icin o vektorler yoktur ve ReID sessizce devre disi kalir.
    # Gercek bir agirlik vermek, with_reid=true'yu anlamli kilan sarttir.
    reid_model: str = "yolo11n-cls.pt"
    # BoT-SORT, gorunum (ReID) karsilastirmasini bir IoU testinin ARKASINA gizler:
    # bot_sort.py:get_dists icinde IoU'su dusuk ciftler icin gorunum mesafesi 1.0'a
    # sabitlenir. Ultralytics varsayilani 0.5 iken, kapanma sirasindaki Kalman
    # kaymasi IoU'yu sifirladigi icin ReID tam da gerekli oldugu anda devre disi
    # kaliyordu (bkz. DESIGN §10). Dusuk deger = ReID'e daha genis alan.
    # 0.0 = kapi tamamen acik. Olculdu: 0.1'de bile kapanma sonrasi hicbir kimlik
    # korunmuyor, cunku Kalman kaymasi ortusmeyi sifirliyor (DESIGN §10).
    proximity_thresh: float = Field(default=0.0, ge=0.0, le=1.0)
    # Gorunum benzerligi esigi - ReID'in ikinci ayar dugmesi. None birakilirsa
    # Ultralytics'in kendi varsayilani (botsort.yaml) kullanilir; once
    # proximity_thresh'in etkisi olculsun diye simdilik dokunulmuyor.
    appearance_thresh: float | None = None


class StorageSettings(BaseModel):
    """SQLite veritabani ve kanit karesi depolama ayarlari."""

    database_path: str = "data/eye.db"
    evidence_dir: str = "frames"
    position_sample_hz: float = 1.5


class ApiSettings(BaseModel):
    """FastAPI sunucu ayarlari."""

    host: str = "0.0.0.0"
    port: int = 8000


class Settings(BaseSettings):
    """Tum uygulama ayarlarinin tek giris noktasi."""

    project_name: str = "EYE"
    camera: CameraSettings = Field(default_factory=CameraSettings)
    detection: DetectionSettings = Field(default_factory=DetectionSettings)
    tracking: TrackingSettings = Field(default_factory=TrackingSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)

    model_config = SettingsConfigDict(
        env_prefix="EYE_",
        env_nested_delimiter="__",
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        yaml_file=CONFIG_FILE,
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Kaynak onceligini belirler: onde olan kazanir, yani .env config.yaml'i ezer."""
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )


@lru_cache
def get_settings() -> Settings:
    """Ayarlari (bir kez okuyup onbellekleyerek) dondurur."""
    return Settings()
