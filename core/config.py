"""Configurações centralizadas carregadas a partir do arquivo .env."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Parâmetros de ambiente do LowTicket Radar."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Apify
    apify_api_token: str = Field(default="", alias="APIFY_API_TOKEN")
    apify_actor_id: str = Field(
        default="curious_coder/facebook-ads-library-scraper",
        alias="APIFY_ACTOR_ID",
    )
    max_items_per_search: int = Field(default=50, ge=1, le=1000, alias="MAX_ITEMS_PER_SEARCH")

    # Gemini AI
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    # Thresholds & Media
    min_score_for_spy: int = Field(default=40, ge=0, alias="MIN_SCORE_FOR_SPY")
    min_score_for_video: int = Field(default=40, ge=0, alias="MIN_SCORE_FOR_VIDEO")
    delete_video_after_analysis: bool = Field(
        default=True,
        alias="DELETE_VIDEO_AFTER_ANALYSIS",
    )

    # Funnel Spy
    funnel_spy_concurrency: int = Field(default=3, ge=1, le=10, alias="FUNNEL_SPY_CONCURRENCY")
    funnel_spy_timeout_ms: int = Field(default=20000, ge=3000, alias="FUNNEL_SPY_TIMEOUT_MS")

    # Banco & Logs
    database_path: str = Field(default="radar.db", alias="DATABASE_PATH")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def base_dir(self) -> Path:
        return PROJECT_ROOT

    @property
    def resolved_database_path(self) -> Path:
        db_path = Path(self.database_path)
        return db_path if db_path.is_absolute() else PROJECT_ROOT / db_path

    @property
    def cache_apify_dir(self) -> Path:
        path = PROJECT_ROOT / "cache" / "apify"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def cache_videos_dir(self) -> Path:
        path = PROJECT_ROOT / "cache" / "videos"
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna instância cacheada das configurações."""
    return Settings()


def reload_settings() -> Settings:
    """Limpa o cache e recarrega variáveis do .env."""
    get_settings.cache_clear()
    return get_settings()
