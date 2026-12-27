from embeddinggemma_service.core.config import MODEL_FILENAME, REPO_ROOT, Settings
from embeddinggemma_service.main import create_app
from fastapi.testclient import TestClient


def test_model_defaults(monkeypatch):
    for name in ("ONESHOT_MODELS_DIR", "EMBEDDING_MODEL_PATH", "TOKENIZER_PATH"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)
    model_dir = REPO_ROOT / "models" / "embeddinggemma-300m"
    assert settings.embedding_model_path == model_dir / MODEL_FILENAME
    assert settings.tokenizer_path == model_dir / "sentencepiece.model"


def test_explicit_files_override_shared_directory(tmp_path, monkeypatch):
    root_env = tmp_path / "root.env"
    root_env.write_text('ONESHOT_MODELS_DIR="local model files"\n', encoding="utf-8")
    service_env = tmp_path / "service.env"
    service_env.write_text('TOKENIZER_PATH="other files/sentencepiece.model"\n', encoding="utf-8")
    monkeypatch.delenv("ONESHOT_MODELS_DIR", raising=False)
    monkeypatch.delenv("TOKENIZER_PATH", raising=False)
    monkeypatch.setenv("EMBEDDING_MODEL_PATH", "")
    monkeypatch.chdir(tmp_path)

    settings = Settings(_env_file=(root_env, service_env))
    model_dir = REPO_ROOT / "local model files" / "embeddinggemma-300m"
    assert settings.embedding_model_path == model_dir / MODEL_FILENAME
    assert settings.tokenizer_path == REPO_ROOT / "other files" / "sentencepiece.model"

    override = tmp_path / "existing model.tflite"
    monkeypatch.setenv("EMBEDDING_MODEL_PATH", str(override))
    assert Settings(_env_file=(root_env, service_env)).embedding_model_path == override


def test_missing_explicit_file_keeps_health_available(tmp_path, caplog):
    missing = tmp_path / "missing model.tflite"
    with TestClient(create_app(Settings(embedding_model_path=missing))) as client:
        assert client.get("/health").status_code == 200
        assert client.post("/v1/embeddings", json={"input": "A shot"}).status_code == 503
    assert f"EMBEDDING_MODEL_PATH must point to a file: {missing}" in caplog.text
