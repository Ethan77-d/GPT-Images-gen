from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException, status

from .config import Settings
from .schemas import SaveImageRequest, SaveImageResponse


PROJECT_ROOT = Path(__file__).resolve().parent.parent
IMAGES_DIR = PROJECT_ROOT / "images"
MAX_IMAGE_BYTES = 80 * 1024 * 1024

CONTENT_TYPE_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/avif": ".avif",
}


async def save_remote_image(
    request: SaveImageRequest,
    settings: Settings,
) -> SaveImageResponse:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    timeout = httpx.Timeout(settings.request_timeout_seconds)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            response = await client.get(request.url)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"下载图片失败: {exc}",
        ) from exc

    if response.is_error:
        raise HTTPException(
            status_code=response.status_code,
            detail=f"下载图片失败，远端状态码: {response.status_code}",
        )

    content_type = response.headers.get("content-type", "").split(";")[0].lower()
    if content_type and not content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"远端返回的不是图片: {content_type}",
        )

    content = response.content
    if not content:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="远端图片内容为空")
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="图片超过 80MB")

    extension = _extension_from_content_type(content_type) or _extension_from_url(request.url) or ".png"
    filename = _build_filename(request, extension)
    target = _unique_path(IMAGES_DIR / filename)
    target.write_bytes(content)
    return SaveImageResponse.from_file(target)


def _extension_from_content_type(content_type: str) -> str | None:
    return CONTENT_TYPE_EXTENSIONS.get(content_type)


def _extension_from_url(url: str) -> str | None:
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    return None


def _build_filename(request: SaveImageRequest, extension: str) -> str:
    task_part = _safe_filename_part(request.task_id or "image")
    index_part = f"-{request.index}" if request.index is not None else ""
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{task_part}{index_part}-{timestamp}{extension}"


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "-" for char in value)
    cleaned = "-".join(part for part in cleaned.split("-") if part)
    return cleaned[:80] or "image"


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    for counter in range(1, 1000):
        candidate = path.with_name(f"{stem}-{counter}{suffix}")
        if not candidate.exists():
            return candidate

    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="无法生成唯一文件名")

