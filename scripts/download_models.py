"""Download the pinned model files for OneShot's bundled services."""

import argparse
import json
import os
import sys
import time
from hashlib import file_digest
from hashlib import sha256 as sha256_digest
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = REPO_ROOT / "models.json"
ATTEMPTS = 3
CHUNK_SIZE = 1024 * 1024


class DownloadError(Exception):
    """Report failures without exposing signed request URLs."""


def _check_existing(target, size_bytes, sha256):
    if not (target.exists() or target.is_symlink()):
        return False
    if target.is_file() and target.stat().st_size == size_bytes:
        with target.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() == sha256:
                print(f"Verified existing file: {target}")
                return True
    raise DownloadError(f"Existing file {target} does not match the manifest and was left in place.")


def download_file(client, url, target, *, size_bytes, sha256):
    """Retry incomplete transfers and publish only a verified file."""
    if _check_existing(target, size_bytes, sha256):
        return
    target.parent.mkdir(parents=True, exist_ok=True)

    for attempt in range(1, ATTEMPTS + 1):
        part = None
        count = 0
        digest = sha256_digest()
        try:
            print(f"Downloading {target.name} ({size_bytes / CHUNK_SIZE:.1f} MiB)", flush=True)
            with client.stream("GET", url) as response:
                response.raise_for_status()
                with NamedTemporaryFile(
                    dir=target.parent, prefix=f".{target.name}.", suffix=".part", delete=False
                ) as stream:
                    part = Path(stream.name)
                    reported = 0
                    for chunk in response.iter_bytes(chunk_size=CHUNK_SIZE):
                        count += len(chunk)
                        if count > size_bytes:
                            raise DownloadError(f"{target.name} exceeds the expected size.")
                        digest.update(chunk)
                        stream.write(chunk)
                        percent = count * 100 // size_bytes
                        if percent >= reported + 10 or percent == 100:
                            print(f"  {percent}%", flush=True)
                            reported = percent
            if count == size_bytes:
                if digest.hexdigest() != sha256:
                    raise DownloadError(f"SHA-256 mismatch for {target.name}.")
                try:
                    # Publish without replacing a file created by another process.
                    if os.name == "nt":
                        part.rename(target)
                    else:
                        target.hardlink_to(part)
                except FileExistsError:
                    if not _check_existing(target, size_bytes, sha256):
                        raise
                print(f"Verified {target}")
                return
            reason = f"received {count} of {size_bytes} bytes"
        except httpx.TransportError as exc:
            reason = type(exc).__name__
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status in (401, 403):
                raise DownloadError(
                    f"Hugging Face denied access to {target.name} (HTTP {status}). "
                    "Accept the model terms and set HF_TOKEN to a token with read access."
                ) from None
            if status not in (408, 429) and not 500 <= status < 600:
                raise DownloadError(f"HTTP {status} while downloading {target.name}.") from None
            reason = f"HTTP {status}"
        except httpx.RequestError as exc:
            raise DownloadError(f"{type(exc).__name__} while downloading {target.name}.") from None
        finally:
            if part is not None:
                part.unlink(missing_ok=True)

        if attempt == ATTEMPTS:
            raise DownloadError(
                f"Download of {target.name} failed after {ATTEMPTS} attempts: {reason}."
            )
        print(f"Retrying {target.name} after {reason} ({attempt + 1}/{ATTEMPTS})", flush=True)
        time.sleep(attempt)


def _settings(service):
    values = {}
    for source in (
        dotenv_values(REPO_ROOT / ".env"),
        dotenv_values(REPO_ROOT / "services" / service / ".env"),
        os.environ,
    ):
        values.update({key.upper(): value for key, value in source.items() if value})
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir", type=Path, help="Override the shared models directory")
    args = parser.parse_args(argv)
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for model in manifest["models"]:
            settings = _settings(model["service"])
            root = args.models_dir or Path(settings.get("ONESHOT_MODELS_DIR", "models"))
            directory = REPO_ROOT / root.expanduser() / model["directory"]
            token = os.environ.get("HF_TOKEN", "").strip() if model["gated"] else ""
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            with httpx.Client(headers=headers, follow_redirects=True, timeout=30) as client:
                for entry in model["files"]:
                    filename = entry["filename"]
                    override = settings.get(entry["path_env"])
                    if override:
                        target = REPO_ROOT / Path(override).expanduser()
                        if not _check_existing(target, entry["size_bytes"], entry["sha256"]):
                            raise DownloadError(f"{entry['path_env']} points to a missing file: {target}")
                        continue
                    url = (
                        f"https://huggingface.co/{model['repo_id']}/resolve/"
                        f"{model['revision']}/{filename}"
                    )
                    download_file(
                        client, url, directory / filename,
                        size_bytes=entry["size_bytes"], sha256=entry["sha256"],
                    )
    except (DownloadError, OSError, ValueError) as exc:
        print(f"Model setup failed: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Model download interrupted. Run the command again to retry.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
