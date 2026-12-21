from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

EVENTS = (
    ("vault", "Vault", "VT"),
    ("bars", "Uneven Bars", "UB"),
    ("beam", "Balance Beam", "BB"),
    ("floor", "Floor Exercise", "FX"),
    ("award", "Award Ceremony", "AW"),
    ("friends", "Pictures with Friends, Family, and Coaches", "FF"),
)
EVENT_ORDER = {kind: index for index, (kind, _label, _short) in enumerate(EVENTS)}


class Gymnast(Base):
    __tablename__ = "gymnasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    club: Mapped[str] = mapped_column(String(160), default="Carolina Gymnastics Academy")
    level: Mapped[str] = mapped_column(String(80), default="")
    division: Mapped[str] = mapped_column(String(80), default="")
    hometown: Mapped[str] = mapped_column(String(120), default="Wilmington, NC")
    bio: Mapped[str] = mapped_column(Text, default="")
    photo_name: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    events: Mapped[list["MeetEvent"]] = relationship(back_populates="gymnast")
    scores: Mapped[list["Score"]] = relationship(back_populates="gymnast")


class Meet(Base):
    __tablename__ = "meets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    short_name: Mapped[str] = mapped_column(String(80), default="")
    kind: Mapped[str] = mapped_column(String(40), default="qualifier")
    season: Mapped[str] = mapped_column(String(20), default="2026-27")
    dates_label: Mapped[str] = mapped_column(String(80), default="")
    start_date: Mapped[str] = mapped_column(String(10), default="")
    end_date: Mapped[str] = mapped_column(String(10), default="")
    venue: Mapped[str] = mapped_column(String(160), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    state: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(String(200), default="")
    optional: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    maps_url: Mapped[str] = mapped_column(String(400), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    events: Mapped[list["MeetEvent"]] = relationship(back_populates="meet")
    scores: Mapped[list["Score"]] = relationship(back_populates="meet")
    links: Mapped[list["MeetLink"]] = relationship(back_populates="meet", cascade="all, delete-orphan")


class MeetLink(Base):
    __tablename__ = "meet_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meet_id: Mapped[int] = mapped_column(ForeignKey("meets.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(400))

    meet: Mapped[Meet] = relationship(back_populates="links")


class MeetEvent(Base):
    __tablename__ = "meet_events"
    __table_args__ = (UniqueConstraint("meet_id", "gymnast_id", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meet_id: Mapped[int] = mapped_column(ForeignKey("meets.id", ondelete="CASCADE"))
    gymnast_id: Mapped[int] = mapped_column(ForeignKey("gymnasts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))

    meet: Mapped[Meet] = relationship(back_populates="events")
    gymnast: Mapped[Gymnast] = relationship(back_populates="events")
    media: Mapped[list["Media"]] = relationship(back_populates="event", cascade="all, delete-orphan")


class Media(Base):
    __tablename__ = "media"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("meet_events.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))
    original_name: Mapped[str] = mapped_column(String(240), default="")
    stored_name: Mapped[str] = mapped_column(String(80))
    display_name: Mapped[str] = mapped_column(String(80), default="")
    thumb_name: Mapped[str] = mapped_column(String(80), default="")
    content_type: Mapped[str] = mapped_column(String(80), default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    caption: Mapped[str] = mapped_column(String(240), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    event: Mapped[MeetEvent] = relationship(back_populates="media")
    likes: Mapped[list["Like"]] = relationship(back_populates="media", cascade="all, delete-orphan")
    comments: Mapped[list["Comment"]] = relationship(back_populates="media", cascade="all, delete-orphan")


class Like(Base):
    __tablename__ = "likes"
    __table_args__ = (UniqueConstraint("media_id", "visitor_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"))
    visitor_name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    media: Mapped[Media] = relationship(back_populates="likes")


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"))
    visitor_name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(20), default="family")
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    media: Mapped[Media] = relationship(back_populates="comments")


class Score(Base):
    __tablename__ = "scores"
    __table_args__ = (UniqueConstraint("meet_id", "gymnast_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meet_id: Mapped[int] = mapped_column(ForeignKey("meets.id", ondelete="CASCADE"))
    gymnast_id: Mapped[int] = mapped_column(ForeignKey("gymnasts.id", ondelete="CASCADE"))
    vault: Mapped[float | None] = mapped_column(Float, nullable=True)
    bars: Mapped[float | None] = mapped_column(Float, nullable=True)
    beam: Mapped[float | None] = mapped_column(Float, nullable=True)
    floor: Mapped[float | None] = mapped_column(Float, nullable=True)
    all_around: Mapped[float | None] = mapped_column(Float, nullable=True)
    vault_place: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bars_place: Mapped[int | None] = mapped_column(Integer, nullable=True)
    beam_place: Mapped[int | None] = mapped_column(Integer, nullable=True)
    floor_place: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aa_place: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="manual")
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    screenshot_name: Mapped[str] = mapped_column(String(80), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    meet: Mapped[Meet] = relationship(back_populates="scores")
    gymnast: Mapped[Gymnast] = relationship(back_populates="scores")
