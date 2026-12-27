from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL_PATH = Path(
    r"D:\LLM\liteRT\gemma-4-E2B\gemma-4-E2B-it.litertlm"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 8101

    model_path: Path = DEFAULT_MODEL_PATH

    model_name: str = "gemma-4-E2B-it"
    max_new_tokens: int = 256
    num_threads: int = 4

    # Generation settings (temperature/top-k/top-p are passed through to the
    # litert_lm sampler).
    temperature: float = 0.0
    top_k: int = 40
    top_p: float = 0.95


@lru_cache
def get_settings() -> Settings:
    return Settings()