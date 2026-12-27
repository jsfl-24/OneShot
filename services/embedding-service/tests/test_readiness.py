from unittest.mock import Mock

import pytest
from embeddinggemma_service import main
from embeddinggemma_service.core.config import Settings
from fastapi.testclient import TestClient


@pytest.mark.parametrize("issue", ["missing_files", "invalid_config", "load_failed", None])
def test_readiness_diagnostics(issue, tmp_path, monkeypatch):
    settings = Settings(_env_file=None, embedding_model_path=tmp_path / "missing")
    if issue == "invalid_config":
        monkeypatch.setenv("NUM_THREADS", "invalid")
        monkeypatch.setattr(main, "get_settings", lambda: Settings(_env_file=None))
        settings = None
    elif issue == "load_failed":
        monkeypatch.setattr(main, "_build_services", Mock(side_effect=RuntimeError("private")))
    elif issue is None:
        service = Mock()
        service.embed_batch.return_value = [[0.0] * settings.embedding_dimension]
        monkeypatch.setattr(main, "_build_services", Mock(return_value=service))

    with TestClient(main.create_app(settings)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        response = client.post("/v1/embeddings", json={"input": "Shot"})
        if issue == "invalid_config":
            metadata = client.get("/v1/models")
            assert metadata.status_code == 503
            assert metadata.headers["X-OneShot-Model-Issue"] == issue

    if issue is None:
        assert response.status_code == 200
        assert "X-OneShot-Model-Issue" not in response.headers
        assert response.json()["model"] == settings.model_name
    else:
        assert response.status_code == 503
        assert response.json() == {"detail": "model is not loaded"}
        assert response.headers["X-OneShot-Model-Issue"] == issue
