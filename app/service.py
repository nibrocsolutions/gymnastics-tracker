from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from app.media import MediaError, delete_files
from app.models import EVENTS, Comment, Gymnast, Like, Media, Meet, MeetEvent, Score
from app.seed import GYM, ensure_events

EVENT_LABELS = {kind: label for kind, label, _short in EVENTS}
EVENT_SHORT = {kind: short for kind, _label, short in EVENTS}
CURRENT_SEASON = "2026-27"


def ordered_meets(rows: list[Meet]) -> list[Meet]:
    def season_year(season: str) -> int:
        try:
            return int((season or "0")[:4])
        except ValueError:
            return 0

    return sorted(
        rows,
        key=lambda meet: (
            0 if meet.season == CURRENT_SEASON else 1,
            -season_year(meet.season),
            meet.start_date or "",
            meet.sort_order,
            meet.id,
        ),
    )


def gymnast_out(row: Gymnast) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "club": row.club,
        "level": row.level,
        "division": row.division,
        "hometown": row.hometown,
        "bio": row.bio,
        "photo_url": f"/api/gymnasts/{row.id}/photo/{row.photo_name}" if row.photo_name else "",
    }


def meet_out(row: Meet, gymnast_id: int | None = None) -> dict:
    score = None
    if gymnast_id:
        score = next((item for item in row.scores if item.gymnast_id == gymnast_id), None)
    return {
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "short_name": row.short_name or row.name,
        "kind": row.kind,
        "season": row.season,
        "dates_label": row.dates_label,
        "start_date": row.start_date,
        "end_date": row.end_date,
        "venue": row.venue,
        "city": row.city,
        "state": row.state,
        "address": row.address,
        "optional": bool(row.optional),
        "summary": row.summary,
        "notes": row.notes,
        "website": row.website,
        "maps_url": row.maps_url,
        "links": [{"label": link.label, "url": link.url} for link in row.links],
        "score": score_out(score) if score else None,
        "place": f"{row.city}, {row.state}".strip(", "),
    }


def score_out(row: Score | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "meet_id": row.meet_id,
        "gymnast_id": row.gymnast_id,
        "vault": row.vault,
        "bars": row.bars,
        "beam": row.beam,
        "floor": row.floor,
        "all_around": row.all_around,
        "vault_place": row.vault_place,
        "bars_place": row.bars_place,
        "beam_place": row.beam_place,
        "floor_place": row.floor_place,
        "aa_place": row.aa_place,
        "source": row.source,
        "screenshot_name": row.screenshot_name,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "meet_name": row.meet.short_name if row.meet else "",
        "meet_dates": row.meet.dates_label if row.meet else "",
        "season": row.meet.season if row.meet else "",
        "gymnast_name": row.gymnast.name if row.gymnast else "",
    }


def media_out(row: Media, visitor_name: str = "") -> dict:
    liked = any(like.visitor_name.lower() == visitor_name.lower() for like in row.likes) if visitor_name else False
    return {
        "id": row.id,
        "event_id": row.event_id,
        "kind": row.kind,
        "original_name": row.original_name,
        "caption": row.caption,
        "content_type": row.content_type,
        "size_bytes": row.size_bytes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "file_url": f"/api/media/{row.id}/file",
        "thumb_url": f"/api/media/{row.id}/thumb",
        "like_count": len(row.likes),
        "liked": liked,
        "likes": [like.visitor_name for like in row.likes],
        "comments": [
            {
                "id": comment.id,
                "visitor_name": comment.visitor_name,
                "role": comment.role,
                "body": comment.body,
                "created_at": comment.created_at.isoformat() if comment.created_at else None,
            }
            for comment in sorted(row.comments, key=lambda item: item.created_at or datetime.min)
        ],
    }


def event_out(row: MeetEvent, visitor_name: str = "") -> dict:
    photos = [item for item in row.media if item.kind == "photo"]
    videos = [item for item in row.media if item.kind == "video"]
    return {
        "id": row.id,
        "meet_id": row.meet_id,
        "gymnast_id": row.gymnast_id,
        "kind": row.kind,
        "label": EVENT_LABELS.get(row.kind, row.kind),
        "short": EVENT_SHORT.get(row.kind, row.kind.upper()),
        "gymnast_name": row.gymnast.name if row.gymnast else "",
        "photo_url": f"/api/gymnasts/{row.gymnast.id}/photo/{row.gymnast.photo_name}" if row.gymnast and row.gymnast.photo_name else "",
        "meet_name": row.meet.short_name if row.meet else "",
        "photo_count": len(photos),
        "video_count": len(videos),
        "media": [media_out(item, visitor_name) for item in sorted(row.media, key=lambda item: item.created_at or datetime.min, reverse=True)],
    }


def home_payload(db: Session, gymnast_id: int | None = None) -> dict:
    gymnasts = db.query(Gymnast).order_by(Gymnast.id).all()
    gymnast = next((row for row in gymnasts if row.id == gymnast_id), gymnasts[0] if gymnasts else None)
    meets = ordered_meets(
        db.query(Meet)
        .options(joinedload(Meet.links), joinedload(Meet.scores).joinedload(Score.meet))
        .all()
    )
    today = datetime.now().strftime("%Y-%m-%d")
    upcoming = [meet for meet in meets if meet.season == CURRENT_SEASON and (meet.end_date or meet.start_date) >= today]
    next_meet = upcoming[0] if upcoming else (meets[-1] if meets else None)
    scores = []
    if gymnast:
        scores = (
            db.query(Score)
            .options(joinedload(Score.meet))
            .filter(Score.gymnast_id == gymnast.id)
            .all()
        )
        scores.sort(key=lambda row: row.meet.start_date if row.meet else "")
    best = _bests(scores)
    recent = (
        db.query(Media)
        .options(joinedload(Media.likes), joinedload(Media.comments), joinedload(Media.event).joinedload(MeetEvent.meet))
        .order_by(Media.created_at.desc())
        .limit(8)
        .all()
    )
    cheers = (
        db.query(Comment)
        .options(joinedload(Comment.media).joinedload(Media.event).joinedload(MeetEvent.meet))
        .order_by(Comment.created_at.desc())
        .limit(8)
        .all()
    )
    return {
        "gym": GYM,
        "gymnast": gymnast_out(gymnast) if gymnast else None,
        "gymnasts": [gymnast_out(row) for row in gymnasts],
        "next_meet": meet_out(next_meet, gymnast.id if gymnast else None) if next_meet else None,
        "meets": [meet_out(row, gymnast.id if gymnast else None) for row in meets],
        "bests": best,
        "recent_media": [
            {
                **media_out(item),
                "event_kind": item.event.kind if item.event else "",
                "meet_name": item.event.meet.short_name if item.event and item.event.meet else "",
            }
            for item in recent
        ],
        "cheers": [
            {
                "id": item.id,
                "visitor_name": item.visitor_name,
                "role": item.role,
                "body": item.body,
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "media_id": item.media_id,
                "meet_name": item.media.event.meet.short_name if item.media and item.media.event and item.media.event.meet else "",
            }
            for item in cheers
        ],
    }


def _bests(scores: list[Score]) -> dict:
    best = {"vault": None, "bars": None, "beam": None, "floor": None, "all_around": None}
    for row in scores:
        for key in best:
            value = getattr(row, key)
            if value is None:
                continue
            if best[key] is None or value > best[key]:
                best[key] = value
    return best


def add_gymnast(db: Session, payload: dict) -> Gymnast:
    if db.query(Gymnast).filter(Gymnast.name == payload["name"]).first():
        raise ValueError("That gymnast is already on the team list.")
    row = Gymnast(**payload)
    db.add(row)
    db.commit()
    db.refresh(row)
    ensure_events(db)
    return row


def save_score(db: Session, meet_id: int, payload: dict) -> Score:
    meet = db.get(Meet, meet_id)
    gymnast = db.get(Gymnast, payload["gymnast_id"])
    if not meet or not gymnast:
        raise ValueError("Pick a meet and a gymnast.")
    row = db.query(Score).filter(Score.meet_id == meet_id, Score.gymnast_id == gymnast.id).first()
    values = {key: payload.get(key) for key in (
        "vault", "bars", "beam", "floor", "all_around",
        "vault_place", "bars_place", "beam_place", "floor_place", "aa_place",
        "source", "ocr_text", "screenshot_name",
    )}
    if values["all_around"] is None:
        events = [values[key] for key in ("vault", "bars", "beam", "floor")]
        if all(item is not None for item in events):
            values["all_around"] = round(sum(events), 3)
    if row is None:
        row = Score(meet_id=meet_id, gymnast_id=gymnast.id, **values)
        db.add(row)
    else:
        for key, value in values.items():
            if key == "screenshot_name" and not value:
                continue
            if key == "ocr_text" and not value:
                continue
            setattr(row, key, value)
        row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


def remove_media(db: Session, media_id: int) -> None:
    row = db.get(Media, media_id)
    if not row:
        raise MediaError("That photo or video is already gone.")
    names = {row.stored_name, row.display_name, row.thumb_name}
    db.delete(row)
    db.commit()
    delete_files(*names)
