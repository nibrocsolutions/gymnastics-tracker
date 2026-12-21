from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Gymnast, Meet, MeetLink, Score
from app.seed import ensure_events
from app.service import save_score

logger = logging.getLogger(__name__)
_sync_lock = threading.Lock()

USER_AGENT = "MeetDay/1.0 (gymnastics score sync; +https://github.com/nibrocsolutions/gymnastics-tracker)"
SCORE_KEYS = ("vault", "bars", "beam", "floor", "all_around")
PLACE_KEYS = ("vault_place", "bars_place", "beam_place", "floor_place", "aa_place")
KEEP_SOURCES = {"manual", "screenshot"}

# ScoreKing sometimes uses a different public name than the gym sheet.
MEET_ALIASES = {
    "let_it_snow": "snow-much-fun-2026",
    "let it snow": "snow-much-fun-2026",
    "2025_it's_snow_much_fun!": "snow-much-fun-2025",
    "2025 it's snow much fun!": "snow-much-fun-2025",
    "it's snow much fun!": "snow-much-fun-2025",
}

CLUB_ALIASES = {
    "carolina gymnastics academy": {
        "carolina gymnastics academy",
        "carolina gymnastics",
        "cga",
    },
}

NAME_HINTS = (
    ("snow much fun", "snow much fun"),
    ("let it snow", "snow much fun"),
    ("brittany coppedge", "brittany coppedge"),
    ("brittany coppage", "brittany coppedge"),
    ("candyland", "candyland"),
    ("candy land", "candyland"),
    ("candy cane", "candyland"),
    ("coastal classic", "coastal classic"),
    ("stick it", "stick it"),
    ("state meet", "state"),
    ("regional", "regionals"),
)


@dataclass
class ScoreKingMeet:
    meet_id: str
    name: str
    date_label: str = ""
    start_date: str = ""
    season: str = ""
    teams: list[str] = field(default_factory=list)
    live: bool = False
    url: str = ""


@dataclass
class GymnastScore:
    name: str
    team: str
    vault: float | None = None
    bars: float | None = None
    beam: float | None = None
    floor: float | None = None
    all_around: float | None = None
    vault_place: int | None = None
    bars_place: int | None = None
    beam_place: int | None = None
    floor_place: int | None = None
    aa_place: int | None = None

    def has_scores(self) -> bool:
        return any(getattr(self, key) is not None for key in SCORE_KEYS)


def fetch_html(url: str) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urlopen(request, timeout=30) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, "replace")


def scoreking_url(path: str) -> str:
    return urljoin(settings.scoreking_base.rstrip("/") + "/", path.lstrip("/"))


def meet_page_url(meet_id: str, live: bool = False, session: str | None = None) -> str:
    encoded = quote(meet_id, safe="_-")
    if live and session:
        return scoreking_url(f"live.php?m={encoded}&s={session}")
    if live:
        return scoreking_url(f"live.php?m={encoded}")
    return scoreking_url(f"meet.php?m={encoded}")


def normalize(value: str) -> str:
    text = unescape(value or "").lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def club_matches(gymnast_club: str, team: str) -> bool:
    club = normalize(gymnast_club)
    other = normalize(team)
    if not club or not other:
        return False
    if club == other or club in other or other in club:
        return True
    aliases = CLUB_ALIASES.get(club, {club})
    return other in aliases or any(alias in other or other in alias for alias in aliases)


def names_match(gymnast_name: str, found_name: str) -> bool:
    return normalize(gymnast_name) == normalize(found_name)


def parse_score_number(value: str | None) -> float | None:
    if value is None:
        return None
    text = unescape(str(value)).strip()
    if not text or text in {"-", "—", "&nbsp;"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return round(number, 3)


def parse_place(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"(\d+)", str(value))
    return int(match.group(1)) if match else None


def parse_meet_date(label: str) -> str:
    text = unescape(label or "").strip()
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    match = re.search(r"([A-Za-z]+ \d{1,2}, \d{4})", text)
    if match:
        return parse_meet_date(match.group(1))
    return ""


def season_from_date(start_date: str, scoreking_season: str = "") -> str:
    if scoreking_season and re.fullmatch(r"\d{4}-\d{4}", scoreking_season):
        start, end = scoreking_season.split("-")
        return f"{start}-{end[2:]}"
    if not start_date:
        return "2026-27"
    year = int(start_date[:4])
    month = int(start_date[5:7])
    if month >= 8:
        return f"{year}-{str(year + 1)[2:]}"
    return f"{year - 1}-{str(year)[2:]}"


def meet_id_from_href(href: str) -> str:
    parsed = urlparse(unescape(href))
    query = parse_qs(parsed.query)
    raw = (query.get("m") or query.get("mf") or [""])[0]
    return unquote(raw)


class ResultsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meets: list[ScoreKingMeet] = []
        self.season = ""
        self._in_live = False
        self._card: dict | None = None
        self._capture = ""
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: value or "" for key, value in attrs}
        classes = data.get("class", "")
        if tag == "section" and "live-strip" in classes:
            self._in_live = True
        if tag == "details" and data.get("data-season"):
            self.season = data["data-season"]
        if tag == "a" and "card" in classes and data.get("href"):
            href = data["href"]
            if href.startswith("live.php") or href.startswith("meet.php"):
                self._card = {
                    "href": href,
                    "teams": [unescape(part) for part in data.get("data-teams", "").split("|") if part],
                    "live": href.startswith("live.php") or self._in_live,
                    "name": "",
                    "date_label": "",
                    "paragraphs": [],
                }
                self._capture = ""
                self._text = []
        if self._card is not None and tag in {"h3", "p"}:
            self._capture = tag
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "section" and self._in_live and self._card is None:
            self._in_live = False
        if self._card is None:
            return
        if tag in {"h3", "p"} and self._capture == tag:
            text = unescape(" ".join("".join(self._text).split()))
            if tag == "h3":
                self._card["name"] = text
            elif text:
                self._card["paragraphs"].append(text)
            self._capture = ""
            self._text = []
        if tag == "a":
            self._finish_card()

    def handle_data(self, data: str) -> None:
        if self._card is not None and self._capture:
            self._text.append(data)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def _finish_card(self) -> None:
        card = self._card
        self._card = None
        if not card:
            return
        meet_id = meet_id_from_href(card["href"])
        if not meet_id:
            return
        date_label = ""
        for paragraph in card["paragraphs"]:
            if parse_meet_date(paragraph) or re.search(r"\d{4}", paragraph):
                date_label = paragraph
                break
        start_date = parse_meet_date(date_label)
        self.meets.append(
            ScoreKingMeet(
                meet_id=meet_id,
                name=card["name"] or meet_id.replace("_", " "),
                date_label=date_label,
                start_date=start_date,
                season=season_from_date(start_date, "" if card["live"] else self.season),
                teams=card["teams"],
                live=card["live"],
                url=scoreking_url(card["href"]),
            )
        )


class ScoreTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[GymnastScore] = []
        self._in_row = False
        self._in_name = False
        self._in_team = False
        self._in_cell = False
        self._cell_class = ""
        self._cell_value = ""
        self._place_title = ""
        self._cells: list[tuple[str, str, str]] = []
        self._name_parts: list[str] = []
        self._team_parts: list[str] = []
        self._capture_place = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: value or "" for key, value in attrs}
        classes = data.get("class", "")
        if tag == "tr" and "group" not in classes:
            self._in_row = True
            self._cells = []
            self._name_parts = []
            self._team_parts = []
        if not self._in_row:
            return
        if tag == "td" and "name" in classes:
            self._in_name = True
        elif tag == "span" and "team" in classes:
            self._in_team = True
        elif tag == "td":
            self._in_cell = True
            self._cell_class = classes
            self._cell_value = data.get("data-v", "")
            self._place_title = ""
        elif tag == "span" and "pl" in classes.split():
            self._capture_place = True
            self._place_title = data.get("title", "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self._in_team:
            self._in_team = False
        elif tag == "td" and self._in_name:
            self._in_name = False
        elif tag == "span" and self._capture_place:
            self._capture_place = False
        elif tag == "td" and self._in_cell:
            self._cells.append((self._cell_class, self._cell_value, self._place_title))
            self._in_cell = False
            self._cell_value = ""
            self._place_title = ""
        elif tag == "tr" and self._in_row:
            self._finish_row()
            self._in_row = False

    def handle_data(self, data: str) -> None:
        if self._in_team:
            if self._team_parts:
                self._team_parts.append(" ")
            self._team_parts.append(data)
        elif self._in_name:
            self._name_parts.append(data)
        elif self._in_cell and not self._cell_value and not self._capture_place:
            self._cell_value += data

    def _finish_row(self) -> None:
        name = unescape(" ".join("".join(self._name_parts).split()))
        team = unescape(" ".join("".join(self._team_parts).split()))
        if not name or len(self._cells) < 5:
            return
        values = [parse_score_number(cell[1]) for cell in self._cells[:5]]
        places = [parse_place(cell[2]) for cell in self._cells[:5]]
        row = GymnastScore(
            name=name,
            team=team,
            vault=values[0],
            bars=values[1],
            beam=values[2],
            floor=values[3],
            all_around=values[4],
            vault_place=places[0],
            bars_place=places[1],
            beam_place=places[2],
            floor_place=places[3],
            aa_place=places[4],
        )
        if row.has_scores():
            self.rows.append(row)


def parse_results(html: str) -> list[ScoreKingMeet]:
    parser = ResultsParser()
    parser.feed(html)
    return parser.meets


def parse_score_table(html: str) -> list[GymnastScore]:
    parser = ScoreTableParser()
    parser.feed(html)
    return parser.rows


def parse_live_sessions(html: str, meet_id: str) -> list[str]:
    pattern = rf"live\.php\?m={re.escape(meet_id)}(?:&amp;|&)s=(\d+)"
    found = re.findall(pattern, html)
    if found:
        return list(dict.fromkeys(found))
    return re.findall(r'href="live\.php\?m=[^"]+(?:&amp;|&)s=(\d+)"', html)


def find_gymnast_score(rows: list[GymnastScore], gymnast: Gymnast) -> GymnastScore | None:
    named = [row for row in rows if names_match(gymnast.name, row.name)]
    if not named:
        return None
    clubbed = [row for row in named if club_matches(gymnast.club, row.team)]
    if clubbed:
        return clubbed[0]
    if len(named) == 1 and not named[0].team:
        return named[0]
    return None


def alias_slug(meet: ScoreKingMeet) -> str | None:
    keys = {normalize(meet.meet_id).replace(" ", "_"), normalize(meet.name), meet.meet_id.lower()}
    for key in keys:
        slug = MEET_ALIASES.get(key) or MEET_ALIASES.get(key.replace("_", " "))
        if slug:
            return slug
    return MEET_ALIASES.get(meet.meet_id.lower())


def hint_for(name: str) -> str:
    text = normalize(name)
    for needle, hint in NAME_HINTS:
        if needle in text:
            return hint
    return text


def dates_overlap(meet: Meet, start_date: str) -> bool:
    if not start_date:
        return False
    start = meet.start_date or start_date
    end = meet.end_date or meet.start_date or start_date
    return start <= start_date <= end or abs(_days(start, start_date)) <= 10


def _days(left: str, right: str) -> int:
    try:
        a = datetime.strptime(left, "%Y-%m-%d")
        b = datetime.strptime(right, "%Y-%m-%d")
    except ValueError:
        return 999
    return abs((a - b).days)


def match_existing_meet(db: Session, found: ScoreKingMeet) -> Meet | None:
    slug = alias_slug(found)
    if slug:
        row = db.query(Meet).filter(Meet.slug == slug).first()
        if row:
            return row
    hint = hint_for(found.name)
    season = found.season or season_from_date(found.start_date)
    candidates = db.query(Meet).all()
    for meet in candidates:
        if season and meet.season and meet.season != season:
            continue
        meet_hint = hint_for(f"{meet.name} {meet.short_name} {meet.slug}")
        if hint and meet_hint and (hint == meet_hint or hint in meet_hint or meet_hint in hint):
            if not found.start_date or dates_overlap(meet, found.start_date) or meet.season == season:
                if found.start_date and meet.start_date and not dates_overlap(meet, found.start_date):
                    continue
                return meet
    return None


def slugify(value: str) -> str:
    slug = normalize(value).replace(" ", "-")[:70]
    return slug or "scoreking-meet"


def ensure_meet(db: Session, found: ScoreKingMeet) -> Meet:
    existing = match_existing_meet(db, found)
    if existing:
        _ensure_scoreking_link(db, existing, found)
        return existing
    season = found.season or season_from_date(found.start_date)
    base = slugify(f"{found.name}-{found.start_date or season}")
    slug = base
    suffix = 2
    while db.query(Meet).filter(Meet.slug == slug).first():
        slug = f"{base}-{suffix}"
        suffix += 1
    last = db.query(Meet).order_by(Meet.sort_order.desc()).first()
    row = Meet(
        slug=slug,
        name=found.name,
        short_name=found.name[:80],
        kind="meet",
        season=season,
        dates_label=found.date_label or found.start_date,
        start_date=found.start_date,
        end_date=found.start_date,
        summary=f"Scores from ScoreKing for {found.name}.",
        notes="Added automatically when ScoreKing posted scores for this gymnast.",
        website=found.url or meet_page_url(found.meet_id),
        sort_order=(last.sort_order + 1) if last else 1,
    )
    db.add(row)
    db.flush()
    _ensure_scoreking_link(db, row, found)
    db.commit()
    ensure_events(db)
    return row


def _ensure_scoreking_link(db: Session, meet: Meet, found: ScoreKingMeet) -> None:
    url = found.url or meet_page_url(found.meet_id)
    exists = (
        db.query(MeetLink)
        .filter(MeetLink.meet_id == meet.id, MeetLink.url == url)
        .first()
    )
    if not exists:
        db.add(MeetLink(meet_id=meet.id, label="ScoreKing", url=url))
        db.commit()


def wanted_seasons() -> set[str]:
    configured = {part.strip() for part in settings.scoreking_seasons.split(",") if part.strip()}
    return configured or {"2025-2026", "2026-2027"}


def club_wanted(gymnasts: list[Gymnast], meet: ScoreKingMeet) -> bool:
    if meet.live or not meet.teams:
        return True
    return any(club_matches(gymnast.club, team) for gymnast in gymnasts for team in meet.teams)


def load_meet_scores(meet: ScoreKingMeet, getter=fetch_html) -> list[GymnastScore]:
    meet_id = meet.meet_id
    final_url = meet_page_url(meet_id)
    try:
        html = getter(final_url)
        rows = parse_score_table(html)
        if rows:
            return rows
    except (HTTPError, URLError, TimeoutError, ValueError):
        logger.info("ScoreKing final page missing for %s", meet_id)
    live_url = meet_page_url(meet_id, live=True)
    try:
        html = getter(live_url)
    except (HTTPError, URLError, TimeoutError, ValueError):
        return []
    rows = parse_score_table(html)
    sessions = parse_live_sessions(html, meet_id)
    for session in sessions:
        try:
            page = getter(meet_page_url(meet_id, live=True, session=session))
        except (HTTPError, URLError, TimeoutError, ValueError):
            continue
        rows.extend(parse_score_table(page))
        time.sleep(settings.scoreking_pause_seconds)
    # Keep the latest row for each gymnast name + team.
    latest: dict[tuple[str, str], GymnastScore] = {}
    for row in rows:
        latest[(normalize(row.name), normalize(row.team))] = row
    return list(latest.values())


def apply_score(db: Session, meet: Meet, gymnast: Gymnast, found: GymnastScore) -> bool:
    existing = db.query(Score).filter(Score.meet_id == meet.id, Score.gymnast_id == gymnast.id).first()
    if existing and existing.source in KEEP_SOURCES:
        return False
    payload = {
        "gymnast_id": gymnast.id,
        "vault": found.vault,
        "bars": found.bars,
        "beam": found.beam,
        "floor": found.floor,
        "all_around": found.all_around,
        "vault_place": found.vault_place,
        "bars_place": found.bars_place,
        "beam_place": found.beam_place,
        "floor_place": found.floor_place,
        "aa_place": found.aa_place,
        "source": "scoreking",
    }
    save_score(db, meet.id, payload)
    return True


def sync_scores(db: Session, getter=fetch_html) -> dict:
    gymnasts = db.query(Gymnast).order_by(Gymnast.id).all()
    if not gymnasts:
        return {"checked": 0, "saved": 0, "meets": []}
    html = getter(scoreking_url("results.php"))
    catalog = parse_results(html)
    seasons = wanted_seasons()
    candidates = []
    seen: set[str] = set()
    for meet in catalog:
        season_key = meet.season
        if re.fullmatch(r"\d{4}-\d{2}", meet.season or ""):
            season_key = f"{meet.season[:4]}-20{meet.season[-2:]}"
        if not meet.live and season_key and season_key not in seasons:
            continue
        if meet.meet_id in seen:
            continue
        if not club_wanted(gymnasts, meet) and alias_slug(meet) is None:
            continue
        seen.add(meet.meet_id)
        candidates.append(meet)
    # Always look at the known first-meet alias, even if the hub listing changes.
    if "Let_It_Snow" not in seen:
        candidates.append(
            ScoreKingMeet(
                meet_id="Let_It_Snow",
                name="Let It Snow",
                start_date="2026-12-19",
                season="2026-27",
                live=True,
                url=scoreking_url("live.php?m=Let_It_Snow&s=8"),
            )
        )
    saved = 0
    imported = []
    for found_meet in candidates:
        rows = load_meet_scores(found_meet, getter=getter)
        matched_any = False
        for gymnast in gymnasts:
            score = find_gymnast_score(rows, gymnast)
            if not score:
                continue
            meet = ensure_meet(db, found_meet)
            if apply_score(db, meet, gymnast, score):
                saved += 1
                matched_any = True
        if matched_any:
            imported.append(found_meet.name)
        time.sleep(settings.scoreking_pause_seconds)
    logger.info("ScoreKing sync saved %s scores from %s", saved, imported)
    return {"checked": len(candidates), "saved": saved, "meets": imported}


def is_meet_day(db: Session, today: str | None = None) -> bool:
    today = today or datetime.now().strftime("%Y-%m-%d")
    meets = db.query(Meet).all()
    for meet in meets:
        start = meet.start_date or ""
        end = meet.end_date or start
        if start and start <= today <= end:
            return True
    return False


def sync_interval_seconds(db: Session) -> float:
    if is_meet_day(db):
        return max(60.0, float(settings.score_sync_meet_minutes) * 60)
    return max(1.0, float(settings.score_sync_hours)) * 3600


def sync_scores_safe() -> dict:
    from app.database import SessionLocal

    if not _sync_lock.acquire(blocking=False):
        return {"checked": 0, "saved": 0, "meets": [], "busy": True}
    db = SessionLocal()
    try:
        return sync_scores(db)
    except Exception:
        logger.exception("ScoreKing sync failed")
        return {"checked": 0, "saved": 0, "meets": [], "error": "sync failed"}
    finally:
        db.close()
        _sync_lock.release()
