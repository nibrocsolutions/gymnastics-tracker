from __future__ import annotations

import re
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.media import MediaError

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:
    pass

SCORE = r"(10(?:\.0{1,3})?|[0-9]\.\d{1,3}|[0-9])"
AA_SCORE = r"((?:[1-3]?\d|40)(?:\.\d{1,3})?)"
EVENT_ALIASES = {
    "vault": ("vault", "vt"),
    "bars": ("uneven bars", "uneven", "bars", "ub"),
    "beam": ("balance beam", "beam", "bb"),
    "floor": ("floor exercise", "floor", "fx"),
    "all_around": ("all-around", "all around", "allaround", "aa"),
}


def read_score_image(data: bytes) -> tuple[str, Image.Image]:
    if not data:
        raise MediaError("That screenshot was empty.")
    if len(data) > 20_000_000:
        raise MediaError("That screenshot is too large.")
    try:
        image = Image.open(BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise MediaError("That file isn't a picture this app can read.") from exc
    image = ImageOps.exif_transpose(image) or image
    return ocr_image(image), image


def ocr_image(image: Image.Image) -> str:
    try:
        import pytesseract
        from pytesseract import TesseractError, TesseractNotFoundError
    except ImportError as exc:
        raise MediaError("This machine can't read pictures yet.") from exc

    rgb = image.convert("RGB")
    longest = max(rgb.size)
    if longest > 2400:
        rgb.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    elif 0 < longest < 1400:
        rgb = rgb.resize((rgb.width * 2, rgb.height * 2), Image.Resampling.LANCZOS)
    gray = ImageOps.autocontrast(ImageOps.grayscale(rgb))
    try:
        text = pytesseract.image_to_string(gray, config="--psm 6")
    except TesseractNotFoundError as exc:
        raise MediaError("This machine can't read pictures yet. Install Tesseract.") from exc
    except TesseractError as exc:
        raise MediaError("That screenshot couldn't be read.") from exc
    return text or ""


def parse_scores(text: str, gymnast_name: str = "") -> dict:
    cleaned = _normalize(text)
    found: dict[str, float | int | None] = {
        "vault": None,
        "bars": None,
        "beam": None,
        "floor": None,
        "all_around": None,
        "vault_place": None,
        "bars_place": None,
        "beam_place": None,
        "floor_place": None,
        "aa_place": None,
    }
    for key, aliases in EVENT_ALIASES.items():
        score, place = _labeled_score(cleaned, aliases, aa=(key == "all_around"))
        found[key] = score
        place_key = "aa_place" if key == "all_around" else f"{key}_place"
        found[place_key] = place

    if gymnast_name:
        row = _row_for_name(cleaned, gymnast_name)
        if row:
            _fill_from_row(found, row)

    if not any(found[key] is not None for key in ("vault", "bars", "beam", "floor")):
        loose = _loose_event_scores(cleaned)
        for key, value in loose.items():
            if found[key] is None:
                found[key] = value

    events = [found[key] for key in ("vault", "bars", "beam", "floor")]
    if found["all_around"] is None and all(value is not None for value in events):
        found["all_around"] = round(sum(events), 3)  # type: ignore[arg-type]
    found["matched_name"] = bool(gymnast_name and _name_in_text(cleaned, gymnast_name))
    found["ocr_text"] = text
    return found


def _normalize(text: str) -> str:
    text = text.replace("—", "-").replace("–", "-")
    text = re.sub(r"[|]", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text


def _labeled_score(text: str, aliases: tuple[str, ...], aa: bool) -> tuple[float | None, int | None]:
    for alias in aliases:
        number = AA_SCORE if aa else SCORE
        pattern = rf"(?i)\b{re.escape(alias)}\b[^\n]{{0,40}}?{number}"
        match = re.search(pattern, text)
        if not match:
            continue
        score = _as_score(match.group(1), aa=aa)
        if score is None:
            continue
        window = text[match.end() : match.end() + 24]
        place = _place_in(window) or _place_in(match.group(0))
        return score, place
    return None, None


def _row_for_name(text: str, gymnast_name: str) -> list[float]:
    parts = [part for part in re.split(r"\s+", gymnast_name.strip()) if part]
    if not parts:
        return []
    last = parts[-1]
    first = parts[0]
    for line in text.splitlines():
        low = line.lower()
        if last.lower() in low and (first.lower() in low or "," in line):
            numbers = [_as_score(item, aa=False) for item in re.findall(SCORE, line)]
            event_scores = [item for item in numbers if item is not None and item <= 10]
            aa_scores = [_as_score(item, aa=True) for item in re.findall(r"\b\d{2}\.\d{1,3}\b", line)]
            aa_scores = [item for item in aa_scores if item is not None]
            if len(event_scores) >= 4:
                row = event_scores[:4]
                if aa_scores:
                    row.append(aa_scores[0])
                elif len(event_scores) >= 5 and event_scores[4] > 10:
                    row.append(event_scores[4])
                return row
    return []


def _fill_from_row(found: dict, row: list[float]) -> None:
    keys = ("vault", "bars", "beam", "floor")
    for key, value in zip(keys, row):
        if found[key] is None:
            found[key] = value
    if len(row) >= 5 and found["all_around"] is None:
        found["all_around"] = row[4]


def _loose_event_scores(text: str) -> dict[str, float]:
    values = []
    for item in re.findall(SCORE, text):
        score = _as_score(item, aa=False)
        if score is not None and 1 <= score <= 10:
            values.append(score)
    if len(values) >= 4:
        return dict(zip(("vault", "bars", "beam", "floor"), values[:4]))
    return {}


def _as_score(raw: str, aa: bool) -> float | None:
    try:
        value = float(raw)
    except ValueError:
        return None
    if aa:
        return value if 0 <= value <= 40 else None
    return value if 0 <= value <= 10 else None


def _place_in(text: str) -> int | None:
    match = re.search(r"(?i)(?:place|pl|#)?\s*(\d{1,2})(?:st|nd|rd|th)?\b", text)
    if not match:
        return None
    place = int(match.group(1))
    return place if 1 <= place <= 99 else None


def _name_in_text(text: str, gymnast_name: str) -> bool:
    low = text.lower()
    parts = [part.lower() for part in gymnast_name.split() if part]
    return bool(parts) and all(part in low for part in parts)
