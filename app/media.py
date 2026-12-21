from __future__ import annotations

import re
import shutil
import subprocess
import uuid
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:
    pass

PHOTO_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/heic",
    "image/heif",
    "image/heic-sequence",
    "image/heif-sequence",
}
VIDEO_TYPES = {
    "video/mp4",
    "video/quicktime",
    "video/webm",
    "video/x-m4v",
    "video/3gpp",
    "video/mpeg",
}
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".3gp", ".mpeg", ".mpg"}
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class MediaError(ValueError):
    pass


def media_dir() -> Path:
    path = settings.media_root
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_join(name: str) -> Path:
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        raise MediaError("That file name is not allowed.")
    path = (media_dir() / name).resolve()
    if media_dir().resolve() not in path.parents and path != media_dir().resolve():
        raise MediaError("That file name is not allowed.")
    return path


def classify(filename: str, content_type: str) -> str:
    ext = Path(filename or "").suffix.lower()
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype in PHOTO_TYPES or ext in PHOTO_EXT:
        return "photo"
    if ctype in VIDEO_TYPES or ext in VIDEO_EXT:
        return "video"
    raise MediaError("Upload a photo or a video from the phone.")


def _clean_original(filename: str) -> str:
    base = Path(filename or "upload").name
    cleaned = SAFE_NAME.sub("-", base).strip(".-") or "upload"
    return cleaned[:180]


async def save_upload(upload: UploadFile) -> dict:
    kind = classify(upload.filename or "", upload.content_type or "")
    original = _clean_original(upload.filename or "upload")
    token = uuid.uuid4().hex
    suffix = Path(original).suffix.lower() or (".jpg" if kind == "photo" else ".mp4")
    stored = f"{token}{suffix}"
    dest = safe_join(stored)
    size = 0
    try:
        with dest.open("wb") as handle:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise MediaError(f"That file is larger than {settings.max_upload_mb} MB.")
                handle.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    if size == 0:
        dest.unlink(missing_ok=True)
        raise MediaError("That file was empty.")

    display = stored
    thumb = ""
    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    if kind == "photo":
        display, thumb, content_type = _prepare_photo(dest, token)
    else:
        thumb = _video_poster(dest, token)
        if not content_type:
            content_type = "video/quicktime" if suffix == ".mov" else "video/mp4"

    return {
        "kind": kind,
        "original_name": original,
        "stored_name": stored,
        "display_name": display,
        "thumb_name": thumb,
        "content_type": content_type or "application/octet-stream",
        "size_bytes": size,
    }


def _prepare_photo(source: Path, token: str) -> tuple[str, str, str]:
    try:
        image = Image.open(source)
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        source.unlink(missing_ok=True)
        raise MediaError("That photo could not be opened. Try JPEG or HEIC from the iPhone.") from exc
    image = ImageOps.exif_transpose(image) or image
    rgb = image.convert("RGB")
    display_name = f"{token}.jpg"
    display_path = safe_join(display_name)
    shown = rgb.copy()
    if max(shown.size) > 2400:
        shown.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    shown.save(display_path, format="JPEG", quality=88, optimize=True)
    thumb_name = f"{token}-thumb.jpg"
    thumb = rgb.copy()
    thumb.thumbnail((720, 720), Image.Resampling.LANCZOS)
    thumb.save(safe_join(thumb_name), format="JPEG", quality=82, optimize=True)
    return display_name, thumb_name, "image/jpeg"


def _video_poster(source: Path, token: str) -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return ""
    thumb_name = f"{token}-thumb.jpg"
    dest = safe_join(thumb_name)
    try:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                "0.4",
                "-i",
                str(source),
                "-frames:v",
                "1",
                "-vf",
                "scale=720:-2",
                str(dest),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
    except (subprocess.SubprocessError, OSError):
        dest.unlink(missing_ok=True)
        return ""
    return thumb_name if dest.exists() else ""


def delete_files(*names: str) -> None:
    for name in names:
        if not name:
            continue
        try:
            safe_join(name).unlink(missing_ok=True)
        except MediaError:
            continue


def save_profile_photo(data: bytes) -> str:
    if not data:
        raise MediaError("That photo was empty.")
    try:
        image = Image.open(BytesIO(data))
        image.draft("RGB", (1024, 1024))
        image.load()
        image = ImageOps.exif_transpose(image) or image
        image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        rgb = image.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise MediaError("That photo could not be opened. Try JPEG or HEIC from the iPhone.") from exc
    side = min(rgb.size)
    left = (rgb.width - side) // 2
    top = (rgb.height - side) // 2
    square = rgb.crop((left, top, left + side, top + side))
    square = square.resize((256, 256), Image.Resampling.LANCZOS)
    name = f"profile-{uuid.uuid4().hex}.jpg"
    square.save(safe_join(name), format="JPEG", quality=86, optimize=True)
    return name


def save_score_screenshot(data: bytes, suffix: str = ".jpg") -> str:
    token = uuid.uuid4().hex
    name = f"score-{token}{suffix if suffix.startswith('.') else '.jpg'}"
    safe_join(name).write_bytes(data)
    return name
