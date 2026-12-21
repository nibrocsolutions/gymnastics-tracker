from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Gymnast
from app.seed import refresh_ella_level, seed_if_empty


def setup_module():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()


client = TestClient(app)


def test_health_and_seed():
    assert client.get("/api/health").json()["ok"] is True
    home = client.get("/api/home").json()
    assert home["gymnast"]["name"] == "Ella Corbin"
    assert home["gymnast"]["level"] == "Xcel Silver"
    assert home["gymnast"]["division"] == "First year"
    names = [meet["short_name"] for meet in home["meets"]]
    assert "Snow Much Fun" in names
    assert "Brittany Coppedge" in names
    assert "Candyland" in names
    assert "Coastal Classic" in names
    assert "Stick It" in names
    seasons = [meet["season"] for meet in home["meets"]]
    assert seasons[0] == "2026-27"
    assert seasons[-1] == "2025-26"
    scores = client.get("/api/scores").json()["scores"]
    assert any(score["all_around"] == 36.15 for score in scores)


def test_last_season_meets_follow_this_season():
    meets = client.get("/api/meets").json()
    seasons = [meet["season"] for meet in meets]
    first_last = seasons.index("2025-26")
    assert all(season == "2026-27" for season in seasons[:first_last])
    assert all(season != "2026-27" for season in seasons[first_last:])
    assert meets[0]["slug"] == "snow-much-fun-2026"


def test_manual_scoreking_check(monkeypatch):
    monkeypatch.setattr("app.api.routes.sync_scores_safe", lambda: {"checked": 2, "saved": 1, "meets": ["Let It Snow"]})
    result = client.post("/api/scores/sync")
    assert result.status_code == 200
    assert result.json()["saved"] == 1


def test_meet_has_four_events():
    meets = client.get("/api/meets").json()
    snow = next(meet for meet in meets if meet["slug"] == "snow-much-fun-2026")
    detail = client.get(f"/api/meets/{snow['id']}").json()
    kinds = [event["kind"] for event in detail["events"]]
    assert kinds == ["vault", "bars", "beam", "floor", "award", "friends"]
    assert detail["events"][4]["label"] == "Award Ceremony"
    assert detail["events"][5]["label"] == "Pictures with Friends, Family, and Coaches"
    assert detail["links"]


def test_upload_like_and_comment():
    meets = client.get("/api/meets").json()
    snow = next(meet for meet in meets if meet["slug"] == "snow-much-fun-2026")
    detail = client.get(f"/api/meets/{snow['id']}").json()
    event_id = detail["events"][0]["id"]
    image = Image.new("RGB", (80, 80), (194, 24, 91))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    buffer.seek(0)
    uploaded = client.post(
        f"/api/events/{event_id}/media",
        files=[("files", ("vault.jpg", buffer, "image/jpeg"))],
        data={"caption": "Stuck landing"},
    )
    assert uploaded.status_code == 200, uploaded.text
    media_id = uploaded.json()["saved"][0]
    liked = client.post(f"/api/media/{media_id}/likes", json={"visitor_name": "Aunt May"})
    assert liked.json()["like_count"] == 1
    cheered = client.post(
        f"/api/media/{media_id}/comments",
        json={"visitor_name": "Coach Becky", "role": "coach", "body": "Beautiful stick!"},
    )
    assert cheered.json()["comments"][0]["body"] == "Beautiful stick!"
    file_response = client.get(f"/api/media/{media_id}/file")
    assert file_response.status_code == 200
    assert file_response.headers["content-type"].startswith("image/")
    refreshed = client.get(f"/api/meets/{snow['id']}").json()
    vault = next(event for event in refreshed["events"] if event["id"] == event_id)
    assert vault["photo_count"] >= 1
    assert vault["media"][0]["thumb_url"] == f"/api/media/{media_id}/thumb"


def test_profile_photo_sits_with_gymnast():
    home = client.get("/api/home").json()
    gymnast_id = home["gymnast"]["id"]
    assert home["gymnast"]["photo_url"] == ""
    image = Image.new("RGB", (80, 40), (232, 51, 36))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    buffer.seek(0)
    uploaded = client.post(f"/api/gymnasts/{gymnast_id}/photo", files={"photo": ("ella.jpg", buffer, "image/jpeg")})
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["photo_url"].startswith(f"/api/gymnasts/{gymnast_id}/photo/profile-")
    photo = client.get(uploaded.json()["photo_url"])
    assert photo.status_code == 200
    assert photo.headers["content-type"].startswith("image/")
    assert client.get("/api/home").json()["gymnast"]["photo_url"]


def test_add_gymnast_creates_events(monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.routes.settings.score_sync_enabled", True)
    monkeypatch.setattr("app.api.routes.sync_scores_safe", lambda: calls.append("sync") or {"checked": 1, "saved": 0, "meets": []})
    created = client.post("/api/gymnasts", json={"name": "Sample Teammate", "level": "Xcel Bronze"})
    assert created.status_code == 200
    assert calls == ["sync"]
    assert created.json()["score_sync"]["checked"] == 1
    gymnast_id = created.json()["id"]
    meets = client.get("/api/meets").json()
    detail = client.get(f"/api/meets/{meets[1]['id']}?gymnast_id={gymnast_id}").json()
    assert [event["kind"] for event in detail["events"]] == ["vault", "bars", "beam", "floor", "award", "friends"]


def test_scan_score_screenshot():
    image = Image.new("RGB", (900, 280), "white")
    from PIL import ImageDraw, ImageFont

    draw = ImageDraw.Draw(image)
    draw.text((24, 24), "Ella Corbin", fill="black")
    draw.text((24, 70), "Vault 9.150", fill="black")
    draw.text((24, 110), "Bars 9.300", fill="black")
    draw.text((24, 150), "Beam 8.850", fill="black")
    draw.text((24, 190), "Floor 9.400", fill="black")
    draw.text((24, 230), "All-Around 36.700", fill="black")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    meets = client.get("/api/meets").json()
    snow = next(meet for meet in meets if meet["slug"] == "brittany-coppedge-2027")
    home = client.get("/api/home").json()
    scanned = client.post(
        f"/api/meets/{snow['id']}/scores/scan",
        data={"gymnast_id": str(home["gymnast"]["id"])},
        files={"screenshot": ("scores.png", buffer, "image/png")},
    )
    assert scanned.status_code == 200, scanned.text
    body = scanned.json()
    assert body["vault"] == 9.15
    assert body["all_around"] == 36.7


def test_refresh_ella_from_bronze():
    db = SessionLocal()
    try:
        ella = db.query(Gymnast).filter(Gymnast.name == "Ella Corbin").one()
        ella.level = "Xcel Bronze"
        ella.division = "Jr B"
        db.commit()
        refresh_ella_level(db)
        db.refresh(ella)
        assert ella.level == "Xcel Silver"
        assert ella.division == "First year"
    finally:
        db.close()


def test_save_scores():
    meets = client.get("/api/meets").json()
    snow = next(meet for meet in meets if meet["slug"] == "snow-much-fun-2026")
    home = client.get("/api/home").json()
    saved = client.put(
        f"/api/meets/{snow['id']}/scores",
        json={
            "gymnast_id": home["gymnast"]["id"],
            "vault": 9.1,
            "bars": 9.2,
            "beam": 8.9,
            "floor": 9.4,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["all_around"] == 36.6
