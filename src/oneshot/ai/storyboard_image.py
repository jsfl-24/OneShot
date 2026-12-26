"""Optional loopback Stable Diffusion WebUI adapter."""

import base64
from ipaddress import ip_address

import httpx
import pymupdf

from oneshot.config import settings
from oneshot.schemas import StoryboardPromptText


async def generate_image(prompt: StoryboardPromptText) -> bytes:
    if not settings.STORYBOARD_IMAGE_URL:
        raise RuntimeError("Storyboard images are off. Set STORYBOARD_IMAGE_URL and restart FastAPI.")
    try:
        url = httpx.URL(settings.STORYBOARD_IMAGE_URL)
        local = ip_address(url.host).is_loopback
    except (ValueError, httpx.InvalidURL) as exc:
        raise RuntimeError("STORYBOARD_IMAGE_URL must use a loopback IP address.") from exc
    if not local or url.scheme != "http" or url.path not in {"", "/"} or url.query or url.fragment or url.userinfo:
        raise RuntimeError("STORYBOARD_IMAGE_URL must be a loopback HTTP origin such as http://127.0.0.1:7860.")

    async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=5), trust_env=False) as client:
        response = await client.post(url.copy_with(path="/sdapi/v1/txt2img"), json={
            "prompt": prompt.prompt,
            "negative_prompt": prompt.negative_prompt or "",
            "width": 768,
            "height": 448,
            "batch_size": 1,
            "n_iter": 1,
            "send_images": True,
            "save_images": False,
        })
        response.raise_for_status()
    try:
        encoded = response.json()["images"][0]
        if not isinstance(encoded, str) or len(encoded) > 16 * 1024 * 1024:
            raise ValueError("Invalid image payload size")
        raw = base64.b64decode(encoded, validate=True)
        if not raw.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
            raise ValueError("Unsupported image format")
        return pymupdf.Pixmap(raw).tobytes("png")
    except (ValueError, KeyError, IndexError, TypeError, RuntimeError, pymupdf.mupdf.FzErrorBase) as exc:
        raise ValueError("The local image service did not return a valid storyboard image.") from exc
