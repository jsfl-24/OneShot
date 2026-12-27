import hashlib
import json
import time
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest


@pytest.fixture
def downloader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import download_models

    monkeypatch.setattr(time, "sleep", lambda _: None)
    monkeypatch.setattr(download_models, "CHUNK_SIZE", 2)
    for key in ("ONESHOT_MODELS_DIR", "EMBEDDING_MODEL_PATH", "TOKENIZER_PATH", "MODEL_PATH"):
        monkeypatch.delenv(key, raising=False)
    return download_models


PAYLOAD = b"test model"


def fetch(downloader, target, handler):
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        downloader.download_file(
            client,
            "https://example.invalid/model",
            target,
            size_bytes=len(PAYLOAD),
            sha256=hashlib.sha256(PAYLOAD).hexdigest(),
        )


class InterruptedStream(httpx.SyncByteStream):
    def __iter__(self):
        yield PAYLOAD[:3]
        raise httpx.ReadError("connection lost")


@pytest.mark.parametrize("status", [408, 429, 503])
def test_transient_error_then_interruption_restarts_cleanly(downloader, tmp_path, status):
    target = tmp_path / "model"
    handler = Mock(
        side_effect=[
            httpx.Response(status),
            httpx.Response(200, stream=InterruptedStream()),
            httpx.Response(200, content=PAYLOAD),
        ]
    )
    fetch(downloader, target, handler)
    assert handler.call_count == 3
    assert target.read_bytes() == PAYLOAD
    assert list(tmp_path.iterdir()) == [target]


def test_short_transfer_stops_after_three_attempts(downloader, tmp_path):
    handler = Mock(side_effect=lambda request: httpx.Response(200, content=PAYLOAD[:-1]))
    with pytest.raises(downloader.DownloadError):
        fetch(downloader, tmp_path / "model", handler)
    assert handler.call_count == 3
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("status", [200, 401, 403, 404])
def test_bad_checksum_or_permanent_http_error_never_retries(downloader, tmp_path, status):
    handler = Mock(return_value=httpx.Response(status, content=PAYLOAD[::-1]))
    with pytest.raises(downloader.DownloadError):
        fetch(downloader, tmp_path / "model", handler)
    assert handler.call_count == 1
    assert not list(tmp_path.iterdir())


def test_existing_files_are_never_replaced(downloader, tmp_path):
    target = tmp_path / "model"
    handler = Mock(side_effect=AssertionError("unexpected network request"))
    target.write_bytes(PAYLOAD)
    fetch(downloader, target, handler)
    target.write_bytes(PAYLOAD[::-1])
    with pytest.raises(downloader.DownloadError):
        fetch(downloader, target, handler)
    assert target.read_bytes() == PAYLOAD[::-1]
    handler.assert_not_called()


def test_file_created_during_download_is_preserved(downloader, tmp_path):
    target = tmp_path / "model"

    def concurrent_write(request):
        target.write_bytes(b"existing local model")
        return httpx.Response(200, content=PAYLOAD)

    with pytest.raises(downloader.DownloadError):
        fetch(downloader, target, concurrent_write)
    assert target.read_bytes() == b"existing local model"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("location", ["default", "relative", "absolute"])
def test_cli_uses_pinned_sources_and_requested_directory(
    downloader, monkeypatch, tmp_path, location
):
    models = json.loads(downloader.MANIFEST.read_text(encoding="utf-8"))["models"]
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(downloader, "REPO_ROOT", root)
    monkeypatch.setenv("HF_TOKEN", "test-token")
    download = Mock()
    monkeypatch.setattr(downloader, "download_file", download)

    args = []
    destination = root / "models"
    if location != "default":
        directory = tmp_path / "external" if location == "absolute" else Path("my models")
        args = ["--models-dir", str(directory)]
        destination = root / directory
    assert downloader.main(args) == 0
    expected = []
    for model in models:
        base = f"https://huggingface.co/{model['repo_id']}/resolve/{model['revision']}"
        for file in model["files"]:
            name = file["filename"]
            expected.append(
                (
                    "Bearer test-token" if model["gated"] else None,
                    f"{base}/{name}",
                    destination / model["directory"] / name,
                    {"size_bytes": file["size_bytes"], "sha256": file["sha256"]},
                )
            )
    assert [
        (call.args[0].headers.get("Authorization"), call.args[1], call.args[2], call.kwargs)
        for call in download.call_args_list
    ] == expected


def test_missing_explicit_file_is_not_downloaded(downloader, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(downloader, "REPO_ROOT", tmp_path)
    (tmp_path / ".env").write_text("EMBEDDING_MODEL_PATH=custom.tflite")
    download = Mock()
    monkeypatch.setattr(downloader, "download_file", download)
    assert downloader.main(["--models-dir", "models"]) == 1
    assert "custom.tflite" in capsys.readouterr().err
    download.assert_not_called()
    assert not (tmp_path / "custom.tflite").exists()
