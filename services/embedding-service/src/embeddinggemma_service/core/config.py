from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = SERVICE_ROOT.parents[1]
MODEL_DIRNAME = "embeddinggemma-300m"
MODEL_FILENAME = "embeddinggemma-300M_seq2048_mixed-precision.tflite"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", SERVICE_ROOT / ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 8100

    models_dir: Path = Field(default=REPO_ROOT / "models", validation_alias="ONESHOT_MODELS_DIR")
    embedding_model_path: Path = Field(
        default_factory=lambda data: data["models_dir"] / MODEL_DIRNAME / MODEL_FILENAME
    )
    tokenizer_path: Path = Field(
        default_factory=lambda data: data["models_dir"] / MODEL_DIRNAME / "sentencepiece.model"
    )

    model_name: str = "embeddinggemma-300m"
    embedding_dimension: int = 768
    max_sequence_length: int = 2048

    max_batch_size: int = 32
    truncation_mode: Literal["truncate", "error"] = "truncate"
    num_threads: int = 4

    @field_validator("models_dir", "embedding_model_path", "tokenizer_path")
    @classmethod
    def resolve_model_path(cls, path: Path) -> Path:
        return REPO_ROOT / path.expanduser()


@lru_cache
def get_settings() -> Settings:
    return Settings()
