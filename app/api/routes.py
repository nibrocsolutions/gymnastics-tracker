from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.media import MediaError, delete_files, save_profile_photo, save_score_screenshot, save_upload, safe_join
from app.models import EVENT_ORDER, Comment, Gymnast, Like, Media, Meet, MeetEvent, Score
from app.ocr import parse_scores, read_score_image
from app.schemas import CaptionIn, CommentIn, GymnastIn, LikeIn, MeetIn, ScoreIn
from app.scoreking import sync_scores_safe
from app.seed import GYM, ensure_events
from app.service import (
    add_gymnast,
    event_out,
    gymnast_out,
    home_payload,
    media_out,
    meet_out,
    ordered_meets,
    remove_media,
    save_score,
    score_out,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _meet(db: Session, meet_id: int) -> Meet:
    row = (
        db.query(Meet)
        .options(joinedload(Meet.links), joinedload(Meet.scores).joinedload(Score.meet), joinedload(Meet.events))
        .filter(Meet.id == meet_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "That meet is not on the schedule.")
    return row


def _event(db: Session, event_id: int) -> MeetEvent:
    row = (
        db.query(MeetEvent)
        .options(
            joinedload(MeetEvent.meet),
            joinedload(MeetEvent.gymnast),
            joinedload(MeetEvent.media).joinedload(Media.likes),
            joinedload(MeetEvent.media).joinedload(Media.comments),
        )
        .filter(MeetEvent.id == event_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "That event is not on this meet.")
    return row


def _media(db: Session, media_id: int) -> Media:
    row = (
        db.query(Media)
        .options(joinedload(Media.likes), joinedload(Media.comments), joinedload(Media.event))
        .filter(Media.id == media_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "That photo or video is gone.")
    return row


@router.get("/api/health")
def health() -> dict:
    return {"ok": True, "app": "Meet Day"}


@router.get("/api/home")
def home(gymnast_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    return home_payload(db, gymnast_id)


@router.get("/api/gym")
def gym() -> dict:
    return GYM


@router.get("/api/gymnasts")
def list_gymnasts(db: Session = Depends(get_db)) -> list[dict]:
    return [gymnast_out(row) for row in db.query(Gymnast).order_by(Gymnast.id).all()]


@router.post("/api/gymnasts")
def create_gymnast(payload: GymnastIn, db: Session = Depends(get_db)) -> dict:
    try:
        row = add_gymnast(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    result = gymnast_out(row)
    if settings.score_sync_enabled:
        result["score_sync"] = sync_scores_safe()
    return result


@router.post("/api/gymnasts/{gymnast_id}/photo")
async def upload_gymnast_photo(gymnast_id: int, photo: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    row = db.get(Gymnast, gymnast_id)
    if not row:
        raise HTTPException(404, "That gymnast is not on the list.")
    try:
        name = save_profile_photo(await photo.read())
    except MediaError as exc:
        logger.warning("Profile photo rejected for gymnast %s: %s", gymnast_id, exc)
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.exception("Profile photo failed for gymnast %s", gymnast_id)
        raise HTTPException(400, "That photo could not be opened. Try JPEG or HEIC from the iPhone.") from exc
    previous = row.photo_name
    row.photo_name = name
    db.commit()
    if previous and previous != name:
        delete_files(previous)
    return gymnast_out(row)


def _profile_file(row: Gymnast, photo_name: str | None = None):
    if not row or not row.photo_name or (photo_name and row.photo_name != photo_name):
        raise HTTPException(404, "No profile picture yet.")
    try:
        path = safe_join(row.photo_name)
    except MediaError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not path.exists():
        raise HTTPException(404, "That profile picture is missing.")
    return path


@router.get("/api/gymnasts/{gymnast_id}/photo/{photo_name}")
def gymnast_photo_file(gymnast_id: int, photo_name: str, db: Session = Depends(get_db)):
    row = db.get(Gymnast, gymnast_id)
    path = _profile_file(row, photo_name)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/api/gymnasts/{gymnast_id}/photo")
def gymnast_photo(gymnast_id: int, db: Session = Depends(get_db)):
    row = db.get(Gymnast, gymnast_id)
    path = _profile_file(row)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/api/meets")
def list_meets(gymnast_id: int | None = None, db: Session = Depends(get_db)) -> list[dict]:
    rows = ordered_meets(
        db.query(Meet)
        .options(joinedload(Meet.links), joinedload(Meet.scores).joinedload(Score.meet))
        .all()
    )
    return [meet_out(row, gymnast_id) for row in rows]


@router.post("/api/meets")
def create_meet(payload: MeetIn, db: Session = Depends(get_db)) -> dict:
    slug = "-".join(payload.name.lower().split())[:80]
    if db.query(Meet).filter(Meet.slug == slug).first():
        slug = f"{slug}-{db.query(Meet).count() + 1}"
    last = db.query(Meet).order_by(Meet.sort_order.desc()).first()
    row = Meet(
        slug=slug,
        name=payload.name.strip(),
        short_name=payload.short_name or payload.name.strip(),
        kind=payload.kind,
        season=payload.season,
        dates_label=payload.dates_label,
        start_date=payload.start_date,
        end_date=payload.end_date,
        venue=payload.venue,
        city=payload.city,
        state=payload.state,
        address=payload.address,
        optional=1 if payload.optional else 0,
        summary=payload.summary,
        notes=payload.notes,
        website=payload.website,
        sort_order=(last.sort_order + 1) if last else 1,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    ensure_events(db)
    return meet_out(_meet(db, row.id))


@router.get("/api/meets/{meet_id}")
def get_meet(
    meet_id: int,
    gymnast_id: str = "",
    visitor_name: str = "",
    db: Session = Depends(get_db),
) -> dict:
    gymnast_id = int(gymnast_id) if str(gymnast_id).strip().isdigit() else None
    meet = _meet(db, meet_id)
    gymnasts = db.query(Gymnast).order_by(Gymnast.id).all()
    gymnast = next((row for row in gymnasts if row.id == gymnast_id), gymnasts[0] if gymnasts else None)
    events = []
    if gymnast:
        rows = (
            db.query(MeetEvent)
            .options(
                joinedload(MeetEvent.meet),
                joinedload(MeetEvent.gymnast),
                joinedload(MeetEvent.media).joinedload(Media.likes),
                joinedload(MeetEvent.media).joinedload(Media.comments),
            )
            .filter(MeetEvent.meet_id == meet.id, MeetEvent.gymnast_id == gymnast.id)
            .all()
        )
        events = [event_out(row, visitor_name) for row in sorted(rows, key=lambda item: EVENT_ORDER.get(item.kind, 9))]
    scores = (
        db.query(Score)
        .options(joinedload(Score.meet), joinedload(Score.gymnast))
        .filter(Score.meet_id == meet.id)
        .all()
    )
    payload = meet_out(meet, gymnast.id if gymnast else None)
    payload["gymnast"] = gymnast_out(gymnast) if gymnast else None
    payload["gymnasts"] = [gymnast_out(row) for row in gymnasts]
    payload["events"] = events
    payload["scores"] = [score_out(row) for row in scores]
    return payload


@router.get("/api/events/{event_id}")
def get_event(event_id: int, visitor_name: str = "", db: Session = Depends(get_db)) -> dict:
    return event_out(_event(db, event_id), visitor_name)


@router.post("/api/events/{event_id}/media")
async def upload_media(
    event_id: int,
    files: list[UploadFile] = File(...),
    caption: str = Form(""),
    db: Session = Depends(get_db),
) -> dict:
    event = _event(db, event_id)
    if not files:
        raise HTTPException(400, "Choose a photo or video to upload.")
    saved = []
    try:
        for upload in files:
            info = await save_upload(upload)
            row = Media(event_id=event.id, caption=caption.strip()[:240], **info)
            db.add(row)
            db.flush()
            saved.append(row.id)
        db.commit()
    except MediaError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc
    event = _event(db, event_id)
    return {"saved": saved, "event": event_out(event)}


@router.get("/api/media/{media_id}/file")
def media_file(media_id: int, db: Session = Depends(get_db)):
    row = _media(db, media_id)
    name = row.display_name or row.stored_name
    try:
        path = safe_join(name)
    except MediaError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not path.exists():
        raise HTTPException(404, "That file is missing from the drive.")
    media_type = "image/jpeg" if row.kind == "photo" else (row.content_type or "video/mp4")
    return FileResponse(path, media_type=media_type, content_disposition_type="inline")


@router.get("/api/media/{media_id}/thumb")
def media_thumb(media_id: int, db: Session = Depends(get_db)):
    row = _media(db, media_id)
    name = row.thumb_name or row.display_name or row.stored_name
    try:
        path = safe_join(name)
    except MediaError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not path.exists():
        if row.kind == "video":
            raise HTTPException(404, "No preview yet.")
        raise HTTPException(404, "That file is missing from the drive.")
    return FileResponse(path, media_type="image/jpeg")


@router.patch("/api/media/{media_id}")
def caption_media(media_id: int, payload: CaptionIn, db: Session = Depends(get_db)) -> dict:
    row = _media(db, media_id)
    row.caption = payload.caption.strip()
    db.commit()
    return media_out(_media(db, media_id))


@router.delete("/api/media/{media_id}")
def delete_media(media_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        remove_media(db, media_id)
    except MediaError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}


@router.post("/api/media/{media_id}/likes")
def toggle_like(media_id: int, payload: LikeIn, db: Session = Depends(get_db)) -> dict:
    row = _media(db, media_id)
    existing = next((like for like in row.likes if like.visitor_name.lower() == payload.visitor_name.lower()), None)
    if existing:
        db.delete(existing)
    else:
        db.add(Like(media_id=row.id, visitor_name=payload.visitor_name))
    db.commit()
    return media_out(_media(db, media_id), payload.visitor_name)


@router.post("/api/media/{media_id}/comments")
def add_comment(media_id: int, payload: CommentIn, db: Session = Depends(get_db)) -> dict:
    row = _media(db, media_id)
    db.add(
        Comment(
            media_id=row.id,
            visitor_name=payload.visitor_name,
            role=payload.role,
            body=payload.body,
        )
    )
    db.commit()
    return media_out(_media(db, media_id), payload.visitor_name)


@router.delete("/api/comments/{comment_id}")
def delete_comment(comment_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(Comment, comment_id)
    if not row:
        raise HTTPException(404, "That cheer is already gone.")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/api/scores/sync")
def sync_scoreking() -> dict:
    return sync_scores_safe()


@router.get("/api/scores")
def list_scores(gymnast_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    gymnasts = db.query(Gymnast).order_by(Gymnast.id).all()
    gymnast = next((row for row in gymnasts if row.id == gymnast_id), gymnasts[0] if gymnasts else None)
    query = db.query(Score).options(joinedload(Score.meet), joinedload(Score.gymnast))
    if gymnast:
        query = query.filter(Score.gymnast_id == gymnast.id)
    rows = query.all()
    meet_rank = {meet.id: index for index, meet in enumerate(ordered_meets(db.query(Meet).all()))}
    rows.sort(key=lambda item: meet_rank.get(item.meet_id, 999))
    return {
        "gymnast": gymnast_out(gymnast) if gymnast else None,
        "gymnasts": [gymnast_out(row) for row in gymnasts],
        "scores": [score_out(row) for row in rows],
    }


@router.post("/api/meets/{meet_id}/scores/scan")
async def scan_score(
    meet_id: int,
    gymnast_id: int = Form(...),
    screenshot: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    meet = db.get(Meet, meet_id)
    gymnast = db.get(Gymnast, gymnast_id)
    if not meet or not gymnast:
        raise HTTPException(404, "Pick a meet and a gymnast.")
    data = await screenshot.read()
    try:
        text, image = read_score_image(data)
    except MediaError as exc:
        raise HTTPException(400, str(exc)) from exc
    parsed = parse_scores(text, gymnast.name)
    from io import BytesIO

    buffer = BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=85)
    screenshot_name = save_score_screenshot(buffer.getvalue(), ".jpg")
    parsed["screenshot_name"] = screenshot_name
    parsed["screenshot_url"] = f"/api/scores/screenshots/{screenshot_name}"
    parsed["gymnast_id"] = gymnast.id
    parsed["meet_id"] = meet.id
    parsed["gymnast_name"] = gymnast.name
    return parsed


@router.get("/api/scores/screenshots/{name}")
def score_screenshot(name: str):
    try:
        path = safe_join(name)
    except MediaError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not path.exists() or not name.startswith("score-"):
        raise HTTPException(404, "That screenshot is gone.")
    return FileResponse(path, media_type="image/jpeg")


@router.put("/api/meets/{meet_id}/scores")
def put_score(meet_id: int, payload: ScoreIn, db: Session = Depends(get_db)) -> dict:
    try:
        row = save_score(db, meet_id, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    row = db.query(Score).options(joinedload(Score.meet)).filter(Score.id == row.id).first()
    return score_out(row)
