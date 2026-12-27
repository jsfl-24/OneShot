"""Unit tests for LiteRTEngine using a fake litert_lm module.

The real 2.4 GB model is never loaded in tests; litert_lm is monkeypatched
with a minimal stand-in that mirrors the API surface the engine uses.
"""

import pytest

from litert_llm_service.services.litert_engine import LiteRTEngine


@pytest.fixture(autouse=True)
def fake_model_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "model.litertlm").touch()


def test_missing_model_file(tmp_path):
    missing = tmp_path / "missing.litertlm"
    with pytest.raises(FileNotFoundError, match="MODEL_PATH") as error:
        LiteRTEngine(missing)
    assert str(missing) in str(error.value)


class _FakeSamplerConfig:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _FakeConversation:
    def __init__(self, responses):
        self._responses = list(responses)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def send_message(self, message, max_output_tokens=None):
        self.sent = (message, max_output_tokens)
        return self._responses.pop(0)


class _FakeEngine:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.create_kwargs = []
        self.conversation = None

    def create_conversation(self, **kwargs):
        self.create_kwargs.append(kwargs)
        self.conversation = _FakeConversation(self.responses)
        return self.conversation

    def tokenize(self, text):
        return list(text.encode("utf-8"))

    def detokenize(self, ids):
        return bytes(ids).decode("utf-8")

    def close(self):
        self.closed = True


def _patch_litert_lm(monkeypatch, fake, engine_cls=None):
    import litert_llm_service.services.litert_engine as mod

    class FakeBackend:
        @classmethod
        def CPU(cls, **kwargs):
            return object()

    if engine_cls is None:

        def _default_cls(path, backend=None, **kwargs):
            return fake

        engine_cls = _default_cls

    monkeypatch.setattr(mod.litert_lm.Backend, "CPU", staticmethod(FakeBackend.CPU))
    monkeypatch.setattr(mod.litert_lm, "Engine", engine_cls)
    monkeypatch.setattr(mod.litert_lm, "SamplerConfig", _FakeSamplerConfig)


def test_generate_returns_text(monkeypatch):
    fake = _FakeEngine(responses=[{"content": [{"type": "text", "text": "Hi!"}]}])
    _patch_litert_lm(monkeypatch, fake)

    engine = LiteRTEngine("model.litertlm")
    text = engine.generate(
        [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hello"}],
        max_new_tokens=16,
    )
    assert text == "Hi!"
    assert fake.create_kwargs[0]["system_message"] == "Be brief."
    assert fake.create_kwargs[0]["messages"] == []
    assert fake.conversation.sent == ("Hello", 16)


def test_generate_seeds_history_before_last_turn(monkeypatch):
    fake = _FakeEngine(responses=[{"content": [{"type": "text", "text": "Sure."}]}])
    _patch_litert_lm(monkeypatch, fake)

    engine = LiteRTEngine("model.litertlm")
    engine.generate(
        [
            {"role": "user", "content": "What is 2+2?"},
            {"role": "assistant", "content": "4"},
            {"role": "user", "content": "And +3?"},
        ],
        max_new_tokens=8,
    )
    create_kwargs = fake.create_kwargs[0]
    assert create_kwargs["messages"] == [
        {"role": "user", "content": "What is 2+2?"},
        {"role": "model", "content": "4"},
    ]
    assert fake.conversation.sent == ("And +3?", 8)


def test_generate_maps_string_content_response(monkeypatch):
    fake = _FakeEngine(responses=[{"content": "Plain text answer"}])
    _patch_litert_lm(monkeypatch, fake)

    engine = LiteRTEngine("model.litertlm")
    text = engine.generate([{"role": "user", "content": "Hi"}], max_new_tokens=8)
    assert text == "Plain text answer"


def test_generate_detects_empty_response(monkeypatch):
    fake = _FakeEngine(responses=[{"role": "assistant", "content": []}])
    _patch_litert_lm(monkeypatch, fake)

    engine = LiteRTEngine("model.litertlm")
    with pytest.raises(RuntimeError, match="could not locate"):
        engine.generate([{"role": "user", "content": "Hi"}], max_new_tokens=8)


def test_generate_rejects_empty_messages(monkeypatch):
    _patch_litert_lm(monkeypatch, _FakeEngine())
    engine = LiteRTEngine("model.litertlm")
    with pytest.raises(ValueError, match="messages must not be empty"):
        engine.generate([], max_new_tokens=8)


def test_generate_rejects_messages_without_user_turn(monkeypatch):
    _patch_litert_lm(monkeypatch, _FakeEngine())
    engine = LiteRTEngine("model.litertlm")
    with pytest.raises(ValueError, match="at least one non-system turn"):
        engine.generate([{"role": "system", "content": "only sys"}], max_new_tokens=8)


def test_builds_sampler_config_when_knobs_customized(monkeypatch):
    fake = _FakeEngine(responses=[{"content": "ok"}])
    _patch_litert_lm(monkeypatch, fake)

    engine = LiteRTEngine("model.litertlm", temperature=0.7, top_k=20, top_p=0.9)
    engine.generate([{"role": "user", "content": "Hi"}], max_new_tokens=8)
    sampler = fake.create_kwargs[0]["sampler_config"]
    assert isinstance(sampler, _FakeSamplerConfig)
    assert sampler.kwargs == {"top_k": 20, "top_p": 0.9, "temperature": 0.7}


def test_count_tokens_uses_engine_tokens(monkeypatch):
    _patch_litert_lm(monkeypatch, _FakeEngine())
    engine = LiteRTEngine("model.litertlm")
    assert engine.count_tokens("hi") == 2


def test_close_releases_engine(monkeypatch):
    fake = _FakeEngine()
    _patch_litert_lm(monkeypatch, fake)
    engine = LiteRTEngine("model.litertlm")
    engine.close()
    assert getattr(fake, "closed", False) is True
