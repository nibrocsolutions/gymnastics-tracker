from app.database import Base, SessionLocal, engine
from app.models import Gymnast, Meet, Score
from app.scoreking import (
    ScoreKingMeet,
    alias_slug,
    find_gymnast_score,
    is_meet_day,
    parse_live_sessions,
    parse_results,
    parse_score_table,
    sync_interval_seconds,
    sync_scores,
)
from app.seed import seed_if_empty


def setup_module():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()

RESULTS_HTML = """
<section class="live-strip">
  <a class="card" href="live.php?m=Let_It_Snow">
    <h3>Let It Snow</h3>
    <p>Updated Dec 19, 2026 · 5 sessions</p>
  </a>
</section>
<details class="season" data-season="2026-2027">
  <a class="card" href="meet.php?m=Let_It_Snow" data-teams="Carolina Gymnastics Academy|Rose&#039;s">
    <h3>Let It Snow</h3>
    <p>December 19, 2026</p>
  </a>
</details>
<details class="season" data-season="2025-2026">
  <a class="card" href="meet.php?m=Candyland_AAU_Qualifier" data-teams="Carolina Gymnastics Academy|Everest">
    <h3>Candyland AAU Qualifier</h3>
    <p>February 23, 2026</p>
  </a>
  <a class="card" href="meet.php?m=2025_It%27s_Snow_Much_Fun%21" data-teams="Carolina Gymnastics Academy">
    <h3>2025 It's Snow Much Fun!</h3>
    <p>December 14, 2025</p>
  </a>
</details>
"""

LIVE_HTML = """
<div class="chip-group"><a class="chip" href="live.php?m=Let_It_Snow&amp;s=8">8</a></div>
<table class="scores">
<tbody>
<tr><td class="name">Ella Corbin<span class="team">Carolina Gymnastics Academy</span><span class="team">#2011 · Silver · Jr B</span></td>
<td class="scored">9.2</td><td class="scored">9.375</td><td class="scored">9.05</td><td class="scored">8.925</td><td class="aa">36.55</td></tr>
</tbody>
</table>
"""

FINAL_HTML = """
<table class="scores">
<tbody data-session="8" data-level="Silver" data-group="Jr B">
<tr><td class="name">Ella Corbin<span class="team">Carolina Gymnastics Academy</span></td>
<td data-v="9.2">9.2<span class="pl" title="Place 5">5</span></td>
<td data-v="9.375">9.375<span class="pl" title="Place 6">6</span></td>
<td data-v="9.05">9.05<span class="pl" title="Place 9">9</span></td>
<td data-v="8.925">8.925<span class="pl" title="Place 5">5</span></td>
<td class="aa" data-v="36.55">36.55<span class="pl" title="Place 6">6</span></td></tr>
</tbody>
</table>
"""

CANDYLAND_HTML = """
<table class="scores">
<tbody>
<tr><td class="name">Ella Corbin<span class="team">Carolina Gymnastics</span></td>
<td data-v="9.525">9.525<span class="pl pl2" title="Place 2">2</span></td>
<td data-v="9.3">9.3<span class="pl" title="Place 5">5</span></td>
<td data-v="9.325">9.325<span class="pl" title="Place 6">6</span></td>
<td data-v="9.4">9.4<span class="pl" title="Place 10">10</span></td>
<td class="aa" data-v="37.55">37.55<span class="pl" title="Place 5">5</span></td></tr>
</tbody>
</table>
"""


def test_parse_live_and_final_rows():
    live = parse_score_table(LIVE_HTML)
    assert live[0].name == "Ella Corbin"
    assert live[0].vault == 9.2
    assert live[0].all_around == 36.55
    final = parse_score_table(FINAL_HTML)
    assert final[0].bars == 9.375
    assert final[0].vault_place == 5
    assert final[0].aa_place == 6
    assert parse_live_sessions(LIVE_HTML, "Let_It_Snow") == ["8"]


def test_let_it_snow_maps_to_snow_much_fun():
    meets = parse_results(RESULTS_HTML)
    names = {meet.meet_id: meet for meet in meets}
    assert "Let_It_Snow" in names
    assert alias_slug(names["Let_It_Snow"]) == "snow-much-fun-2026"
    let_it_snow = next(meet for meet in meets if meet.meet_id == "Let_It_Snow" and not meet.live)
    assert let_it_snow.start_date == "2026-12-19"
    last_year = next(meet for meet in meets if "Snow_Much_Fun" in meet.meet_id or "Snow Much Fun" in meet.name)
    assert last_year.start_date == "2025-12-14"
    assert last_year.season == "2025-26"


def test_sync_saves_scoreking_results_and_creates_last_year_meet():
    db = SessionLocal()
    try:
        seed_if_empty(db)
        snow = db.query(Meet).filter(Meet.slug == "snow-much-fun-2026").one()
        ella = db.query(Gymnast).filter(Gymnast.name == "Ella Corbin").one()
        existing = db.query(Score).filter(Score.meet_id == snow.id, Score.gymnast_id == ella.id).first()
        if existing:
            existing.source = "web"
            db.commit()
        pages = {
            "https://scoreking.com/results.php": RESULTS_HTML,
            "https://scoreking.com/meet.php?m=Let_It_Snow": FINAL_HTML,
            "https://scoreking.com/meet.php?m=Candyland_AAU_Qualifier": CANDYLAND_HTML,
            "https://scoreking.com/meet.php?m=2025_It%27s_Snow_Much_Fun%21": FINAL_HTML,
        }

        def getter(url: str) -> str:
            if url not in pages:
                raise ValueError(url)
            return pages[url]

        result = sync_scores(db, getter=getter)
        assert result["saved"] >= 2
        score = db.query(Score).filter(Score.meet_id == snow.id, Score.gymnast_id == ella.id).one()
        assert score.vault == 9.2
        assert score.all_around == 36.55
        assert score.source == "scoreking"
        candyland = db.query(Meet).filter(Meet.name == "Candyland AAU Qualifier").one()
        candy_score = db.query(Score).filter(Score.meet_id == candyland.id, Score.gymnast_id == ella.id).one()
        assert candy_score.vault == 9.525
        found = find_gymnast_score(parse_score_table(CANDYLAND_HTML), ella)
        assert found is not None
        assert found.team == "Carolina Gymnastics"
    finally:
        db.close()


def test_meet_day_uses_thirty_minute_checks():
    db = SessionLocal()
    try:
        seed_if_empty(db)
        snow = db.query(Meet).filter(Meet.slug == "snow-much-fun-2026").one()
        assert is_meet_day(db, snow.start_date) is True
        assert is_meet_day(db, "2026-12-01") is False
        expected = 30 * 60 if is_meet_day(db) else 24 * 3600
        assert sync_interval_seconds(db) == expected
    finally:
        db.close()


def test_alias_helper_for_known_meet():
    meet = ScoreKingMeet(meet_id="Let_It_Snow", name="Let It Snow")
    assert alias_slug(meet) == "snow-much-fun-2026"
