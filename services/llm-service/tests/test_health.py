from fastapi.testclient import TestClient

from litert_llm_service import main as main_module
from litert_llm_service.core.config import Settings


def _build_settings(**overrides) -> Settings:
    kwargs = dict(
        model_path=r"D:\LLM\liteRT\gemma-4-E2B\gemma-4-E2B-it.litertlm",
        model_name="gemma-4-E2B-it",
        max_new_tokens=256,
    )
    kwargs.update(overrides)
    return Settings(**kwargs)


def _stub_services(monkeypatch, services=None):
    """Prevent the lifespan from actually loading the 2.4GB model."""
    monkeypatch.setattr(
        main_module,
        "_build_services",
        lambda settings: services,
    )


def test_health_returns_ok_without_model(monkeypatch) -> None:
    _stub_services(monkeypatch, services=None)
    app = main_module.create_app(_build_settings())
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_models_endpoint_503_when_not_loaded(monkeypatch) -> None:
    _stub_services(monkeypatch, services=None)
    app = main_module.create_app(_build_settings())
    with TestClient(app) as client:
        response = client.get("/v1/models")
    assert response.status_code == 503
    assert response.json() == {"detail": "model is not loaded"}


def test_chat_completions_503_when_not_loaded(monkeypatch) -> None:
    _stub_services(monkeypatch, services=None)
    app = main_module.create_app(_build_settings())
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            json={
                "model": "gemma-4-E2B-it",
                "messages": [{"role": "user", "content": "Hello"}],
            },
        )
    assert response.status_code == 503
    assert response.json() == {"detail": "model is not loaded"}