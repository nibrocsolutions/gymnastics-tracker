from pydantic import BaseModel, Field, field_validator


class GymnastIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    club: str = "Carolina Gymnastics Academy"
    level: str = ""
    division: str = ""
    hometown: str = "Wilmington, NC"
    bio: str = ""

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        name = " ".join(value.split())
        if not name:
            raise ValueError("Give the gymnast a name.")
        return name


class MeetIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    short_name: str = ""
    kind: str = "invitational"
    season: str = "2026-27"
    dates_label: str = ""
    start_date: str = ""
    end_date: str = ""
    venue: str = ""
    city: str = ""
    state: str = ""
    address: str = ""
    optional: bool = False
    summary: str = ""
    notes: str = ""
    website: str = ""


class CaptionIn(BaseModel):
    caption: str = Field(default="", max_length=240)


class LikeIn(BaseModel):
    visitor_name: str = Field(min_length=1, max_length=80)

    @field_validator("visitor_name")
    @classmethod
    def strip_visitor(cls, value: str) -> str:
        name = " ".join(value.split())
        if not name:
            raise ValueError("Add your name so Ella knows who cheered.")
        return name


class CommentIn(LikeIn):
    role: str = "family"
    body: str = Field(min_length=1, max_length=800)

    @field_validator("role")
    @classmethod
    def role_ok(cls, value: str) -> str:
        role = value.strip().lower()
        if role not in {"friend", "family", "coach"}:
            raise ValueError("Pick friend, family, or coach.")
        return role

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        body = value.strip()
        if not body:
            raise ValueError("Write a cheer or a note.")
        return body


class ScoreIn(BaseModel):
    gymnast_id: int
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
    source: str = "manual"
    ocr_text: str = ""
    screenshot_name: str = ""

    @field_validator("vault", "bars", "beam", "floor")
    @classmethod
    def event_score(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if value < 0 or value > 10:
            raise ValueError("Event scores need to be between 0 and 10.")
        return round(value, 3)

    @field_validator("all_around")
    @classmethod
    def aa_score(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if value < 0 or value > 40:
            raise ValueError("All-around scores need to be between 0 and 40.")
        return round(value, 3)
