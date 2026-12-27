from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = SERVICE_ROOT.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", SERVICE_ROOT / ".env"),
        env_ignore_empty=True,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 8101

    models_dir: Path = Field(
        default=REPO_ROOT / "models", validation_alias="ONESHOT_MODELS_DIR"
    )
    model_path: Path = Field(
        default_factory=lambda data: data["models_dir"]
        / "gemma-4-E2B"
        / "gemma-4-E2B-it.litertlm"
    )

    model_name: str = "gemma-4-E2B-it"
    max_new_tokens: int = 256
    num_threads: int = 4

    # Generation settings (temperature/top-k/top-p are passed through to the
    # litert_lm sampler).
    temperature: float = 0.0
    top_k: int = 40
    top_p: float = 0.95

    @field_validator("models_dir", "model_path")
    @classmethod
    def resolve_path(cls, path: Path) -> Path:
        return (REPO_ROOT / path.expanduser()).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
