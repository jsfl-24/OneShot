from pathlib import Path

import pytest
from litert_llm_service.core.config import REPO_ROOT, Settings


@pytest.fixture(autouse=True)
def isolated_paths(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MODEL_PATH", raising=False)
    monkeypatch.delenv("ONESHOT_MODELS_DIR", raising=False)


def test_default_model_location():
    repo = Path(__file__).resolve().parents[3]
    settings = Settings(_env_file=None)
    assert settings.model_path == (
        repo / "models" / "gemma-4-E2B" / "gemma-4-E2B-it.litertlm"
    )


def test_relative_models_dir_and_empty_override(monkeypatch):
    monkeypatch.setenv("ONESHOT_MODELS_DIR", "local weights")
    monkeypatch.setenv("MODEL_PATH", "")
    settings = Settings(_env_file=None)
    assert settings.model_path == (
        REPO_ROOT / "local weights" / "gemma-4-E2B" / "gemma-4-E2B-it.litertlm"
    )


def test_model_path_precedence(tmp_path, monkeypatch):
    root = tmp_path / "root.env"
    service = tmp_path / "service.env"
    root.write_text("MODEL_PATH=root.litertlm")
    service.write_text("MODEL_PATH=~/service.litertlm")
    monkeypatch.setenv("ONESHOT_MODELS_DIR", str(tmp_path))
    assert Settings(_env_file=root).model_path == REPO_ROOT / "root.litertlm"
    files = (root, service)
    assert Settings(_env_file=files).model_path == Path.home() / "service.litertlm"
    custom = tmp_path / "existing model.litertlm"
    monkeypatch.setenv("MODEL_PATH", str(custom))
    assert Settings(_env_file=files).model_path == custom
