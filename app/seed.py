from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import EVENTS, Gymnast, Meet, MeetEvent, MeetLink, Score

GYM = {
    "name": "Carolina Gymnastics Academy",
    "short": "CGA",
    "city": "Wilmington, NC",
    "address": "3529 Carolina Beach Rd, Wilmington, NC 28412",
    "phone": "(910) 796-1896",
    "email": "contact@carolinagymnasticsacademy.com",
    "website": "https://carolinagymnasticsacademy.com/",
    "story": "https://carolinagymnasticsacademy.com/our-story/",
    "contact": "https://carolinagymnasticsacademy.com/contact/",
    "maps": "https://maps.google.com/?q=3529+Carolina+Beach+Rd+Wilmington+NC+28412",
    "team_nc": "https://www.teamncgymnastics.org/",
    "scorebook": "https://meetscorebook.com/gymnast/163984-ella-corbin",
    "club_scores": "https://meetscorebook.com/club/1347-carolina-gymnastics-academy",
}

MEETS = [
    {
        "slug": "snow-much-fun-2025",
        "name": "It's Snow Much Fun!",
        "short_name": "Snow Much Fun 2025",
        "kind": "qualifier",
        "season": "2025-26",
        "dates_label": "December 13, 2025",
        "start_date": "2025-12-13",
        "end_date": "2025-12-13",
        "venue": "Rose's Gymnastics Training Center",
        "city": "Greenville",
        "state": "NC",
        "address": "1802 Old Fire Tower Rd, Greenville, NC 27858",
        "summary": "Last season's first qualifier. Ella competed Xcel Bronze, Jr B, Session 2, and set personal bests on every event.",
        "notes": "Public results list Vault 9.025 (7th), Bars 9.225 (4th), Beam 8.600 (10th), Floor 9.300 (4th), All-around 36.150 (7th).",
        "website": "https://rosesgymnastics.com/its-snow-much-fun/",
        "maps_url": "https://maps.google.com/?q=1802+Old+Fire+Tower+Rd+Greenville+NC+27858",
        "sort_order": 0,
        "links": [
            ("Rose's meet page", "https://rosesgymnastics.com/its-snow-much-fun/"),
            ("Meet Scorebook", "https://meetscorebook.com/gymnast/163984-ella-corbin"),
            ("MyMeetScores", "https://www.mymeetscores.com/mmsmeet4.pl?meetid=1000004936"),
            ("ScoreKing results", "https://scoreking.com/meet.php?m=2025_It's_Snow_Much_Fun!"),
        ],
        "score": {
            "vault": 9.025,
            "bars": 9.225,
            "beam": 8.600,
            "floor": 9.300,
            "all_around": 36.150,
            "vault_place": 7,
            "bars_place": 4,
            "beam_place": 10,
            "floor_place": 4,
            "aa_place": 7,
            "source": "web",
        },
    },
    {
        "slug": "snow-much-fun-2026",
        "name": "1st Qualifier · Snow Much Fun",
        "short_name": "Snow Much Fun",
        "kind": "qualifier",
        "season": "2026-27",
        "dates_label": "December 12/18-20/26 2026",
        "start_date": "2026-12-18",
        "end_date": "2026-12-20",
        "venue": "Roses Training Center",
        "city": "Greenville",
        "state": "NC",
        "address": "1802 Old Fire Tower Rd, Greenville, NC 27858",
        "summary": "Season opener on the CGA team sheet. Public listings call it the 2026 It's Snow Much Fun NC AAU Qualifier, with a Heart of Giving spare-change drive for animal shelters.",
        "notes": "The gym sheet lists December 12/18-20/26 2026. ScoreKing posted this meet as Let It Snow. Meet Day maps that ScoreKing name back to Snow Much Fun and pulls Ella's scores from ScoreKing.",
        "website": "https://meetmaker.com/meetdetails?eid=9624",
        "maps_url": "https://maps.google.com/?q=1802+Old+Fire+Tower+Rd+Greenville+NC+27858",
        "sort_order": 1,
        "links": [
            ("MeetMaker", "https://meetmaker.com/meetdetails?eid=9624"),
            ("Rose's Gymnastics", "https://rosesgymnastics.com/its-snow-much-fun/"),
            ("ScoreKing schedule", "https://scoreking.com/ViewUpcoming.php"),
            ("ScoreKing Let It Snow", "https://scoreking.com/live.php?m=Let_It_Snow&s=8"),
            ("ScoreKing results", "https://scoreking.com/meet.php?m=Let_It_Snow"),
        ],
    },
    {
        "slug": "brittany-coppedge-2027",
        "name": "2nd Qualifier · Brittany Coppedge",
        "short_name": "Brittany Coppedge",
        "kind": "qualifier",
        "season": "2026-27",
        "dates_label": "January 15-17 2027",
        "start_date": "2027-01-15",
        "end_date": "2027-01-17",
        "venue": "Knightdale Gymnastics",
        "city": "Knightdale",
        "state": "NC",
        "address": "540 Hinton Pond Rd Suite 120, Knightdale, NC 27545",
        "summary": "The team sheet spells this Brittany Coppage. The official meet is the Brittany Coppedge NC AAU Qualifier, hosted in honor of a former Knightdale gymnast.",
        "notes": "MeetMaker lists Friday, January 15 through Sunday, January 17, 2027. Carolina Gymnastics Academy is on the participating-club list. Event director: Cris Fuller.",
        "website": "https://meetmaker.com/meetdetails?eid=9619",
        "maps_url": "https://maps.google.com/?q=540+Hinton+Pond+Rd+Knightdale+NC+27545",
        "sort_order": 2,
        "links": [
            ("MeetMaker", "https://meetmaker.com/meetdetails?eid=9619"),
            ("Knightdale meet page", "https://www.knightdalegymnastics.com/about-5"),
            ("ScoreKing schedule", "https://scoreking.com/ViewUpcoming.php"),
        ],
    },
    {
        "slug": "candyland-2027",
        "name": "3rd Qualifier · Candyland",
        "short_name": "Candyland",
        "kind": "qualifier",
        "season": "2026-27",
        "dates_label": "February 2/5-7 2027",
        "start_date": "2027-02-05",
        "end_date": "2027-02-07",
        "venue": "Everest Gymnastics",
        "city": "Cornelius",
        "state": "NC",
        "address": "19340 Liverpool Parkway, Cornelius, NC 28031",
        "summary": "Everest Gymnastics hosts the Candyland AAU Qualifier at Everest Gymnastics North in Cornelius.",
        "notes": "The team sheet lists February 2/5-7 2027. ScoreKing lists a Candy Cane AAU Qualifier at Everest on February 5, 2027. Everest's own page uses the Candyland name. Confirm session times with the gym as they are posted.",
        "website": "https://everest-gymnastics.com/aauqualifier/",
        "maps_url": "https://maps.google.com/?q=19340+Liverpool+Parkway+Cornelius+NC+28031",
        "sort_order": 3,
        "links": [
            ("Everest Candyland page", "https://everest-gymnastics.com/aauqualifier/"),
            ("ScoreKing schedule", "https://scoreking.com/ViewUpcoming.php"),
        ],
    },
    {
        "slug": "coastal-classic-2027",
        "name": "Optional Meet · Coastal Classic",
        "short_name": "Coastal Classic",
        "kind": "optional",
        "season": "2026-27",
        "dates_label": "Thursday, March 4th-Sunday, March 7th 2027",
        "start_date": "2027-03-04",
        "end_date": "2027-03-07",
        "venue": "Myrtle Beach Sports Center",
        "city": "Myrtle Beach",
        "state": "SC",
        "address": "2115 Sports Center Way, Myrtle Beach, SC 29577",
        "optional": 1,
        "summary": "Optional invitational at the beach. Hosted by Thomas Gymnastics at the Beach, two blocks from the ocean.",
        "notes": "The official 2027 Coastal Classic runs March 4–7, 2027. AAU entry is listed at $110, with a weekend spectator pass. Every coach and gymnast is listed to receive a Coastal Classic hoodie.",
        "website": "https://www.coastalclassicmeet.com/",
        "maps_url": "https://maps.google.com/?q=2115+Sports+Center+Way+Myrtle+Beach+SC+29577",
        "sort_order": 4,
        "links": [
            ("Coastal Classic", "https://www.coastalclassicmeet.com/"),
            ("Registration", "https://www.coastalclassicmeet.com/registration"),
            ("MyMeetScores", "https://www.mymeetscores.com/mmsmeet4.pl?meetid=96739"),
        ],
    },
    {
        "slug": "stick-it-2027",
        "name": "4th Qualifier · Stick It",
        "short_name": "Stick It",
        "kind": "qualifier",
        "season": "2026-27",
        "dates_label": "March 12-14 2027",
        "start_date": "2027-03-12",
        "end_date": "2027-03-14",
        "venue": "Carolina Gymnastics Academy",
        "city": "Wilmington",
        "state": "NC",
        "address": "3529 Carolina Beach Road, Wilmington, NC 28412",
        "summary": "Home meet. CGA hosts the Stick It AAU Qualifier in Wilmington, the only gym in town that hosts competitions.",
        "notes": "MeetMaker lists Friday, March 12 through Sunday, March 14, 2027. Event director: Rebecca Bishop. CGA: (910) 796-1896.",
        "website": "https://meetmaker.com/meetdetails?eid=9618",
        "maps_url": "https://maps.google.com/?q=3529+Carolina+Beach+Rd+Wilmington+NC+28412",
        "sort_order": 5,
        "links": [
            ("MeetMaker", "https://meetmaker.com/meetdetails?eid=9618"),
            ("Carolina Gymnastics Academy", "https://carolinagymnasticsacademy.com/"),
            ("ScoreKing schedule", "https://scoreking.com/ViewUpcoming.php"),
        ],
    },
    {
        "slug": "state-2027",
        "name": "State Meet",
        "short_name": "State Meet",
        "kind": "state",
        "season": "2026-27",
        "dates_label": "April 23-25 2027",
        "start_date": "2027-04-23",
        "end_date": "2027-04-25",
        "venue": "Greensboro Coliseum",
        "city": "Greensboro",
        "state": "NC",
        "address": "1921 W Gate City Blvd, Greensboro, NC 27403",
        "summary": "NC AAU State Meet weekend. The team sheet places it at Greensboro Coliseum, the same complex that hosted the 2026 NC AAU State Championship.",
        "notes": "ScoreKing lists the NC AAU State Meet on April 23, 2027. A 2027 MeetMaker page with the venue was not posted yet when this app was built. Last year's AAU state meet was April 24–26, 2026 at Greensboro Coliseum. USA Gymnastics Xcel state meets follow a different calendar.",
        "website": "https://www.teamncgymnastics.org/",
        "maps_url": "https://maps.google.com/?q=Greensboro+Coliseum+1921+W+Gate+City+Blvd+Greensboro+NC",
        "sort_order": 6,
        "links": [
            ("Team NC AAU", "https://www.teamncgymnastics.org/"),
            ("NC AAU events", "https://www.ncaau.org/gymnasticeventinformation"),
            ("2026 state meet listing", "https://www.meetmaker.com/meetdetails?eid=9460"),
            ("ScoreKing schedule", "https://scoreking.com/ViewUpcoming.php"),
        ],
    },
    {
        "slug": "regionals-2027",
        "name": "Regionals",
        "short_name": "Regionals",
        "kind": "regionals",
        "season": "2026-27",
        "dates_label": "May 2027",
        "start_date": "2027-05-01",
        "end_date": "2027-05-31",
        "venue": "Greenville SC",
        "city": "Greenville",
        "state": "SC",
        "address": "Greenville, SC",
        "summary": "The team sheet lists Regionals in May 2027 in Greenville, SC. Greenville hosted the 2026 AAU Southern Regionals at the Greenville Convention Center.",
        "notes": "AAU's published 2027 Southern Regionals listing is May 13–16, 2027 in Knoxville, TN. Keep the gym sheet location here, and update the venue when CGA posts travel details. USA Gymnastics Region 8 Xcel Regionals for 2027 are listed for College Park, GA, April 30–May 2.",
        "website": "https://www.aausports.org/gymnastics/2027-gymnastics-regional-events/",
        "maps_url": "https://maps.google.com/?q=Greenville+Convention+Center+Greenville+SC",
        "sort_order": 7,
        "links": [
            ("AAU 2027 regionals", "https://www.aausports.org/gymnastics/2027-gymnastics-regional-events/"),
            ("2026 Greenville regionals", "https://meetgcc.com/event/greenville-gymnastics-southern-regionals/"),
            ("Region 8 competitions", "https://www.region8gymnastics.org/competitions"),
        ],
    },
]


def ensure_gymnast_columns(db: Session) -> None:
    rows = db.execute(text("PRAGMA table_info(gymnasts)")).fetchall()
    names = {row[1] for row in rows}
    if "photo_name" not in names:
        db.execute(text("ALTER TABLE gymnasts ADD COLUMN photo_name VARCHAR(80) DEFAULT ''"))
        db.commit()


def seed_if_empty(db: Session) -> None:
    ensure_gymnast_columns(db)
    if db.query(Gymnast).first():
        refresh_ella_level(db)
        refresh_scoreking_links(db)
        ensure_events(db)
        return
    ella = Gymnast(
        name="Ella Corbin",
        club="Carolina Gymnastics Academy",
        level="Xcel Silver",
        division="First year",
        hometown="Wilmington, NC",
        bio="Ella trains and competes with Carolina Gymnastics Academy in Wilmington, NC. She was Xcel Bronze last season and is first-year Xcel Silver this year, on the CGA team schedule for the 2026-27 AAU qualifiers, state, and regionals.",
    )
    db.add(ella)
    db.flush()
    for item in MEETS:
        meet = Meet(**{key: value for key, value in item.items() if key not in {"links", "score"}})
        db.add(meet)
        db.flush()
        for label, url in item.get("links", []):
            db.add(MeetLink(meet_id=meet.id, label=label, url=url))
        score = item.get("score")
        if score:
            db.add(Score(meet_id=meet.id, gymnast_id=ella.id, **score))
    db.commit()
    refresh_scoreking_links(db)
    ensure_events(db)


def refresh_scoreking_links(db: Session) -> None:
    wanted = {
        "snow-much-fun-2025": (
            "ScoreKing results",
            "https://scoreking.com/meet.php?m=2025_It's_Snow_Much_Fun!",
        ),
        "snow-much-fun-2026": (
            "ScoreKing Let It Snow",
            "https://scoreking.com/live.php?m=Let_It_Snow&s=8",
        ),
    }
    changed = False
    for slug, (label, url) in wanted.items():
        meet = db.query(Meet).filter(Meet.slug == slug).first()
        if not meet:
            continue
        exists = db.query(MeetLink).filter(MeetLink.meet_id == meet.id, MeetLink.url == url).first()
        if not exists:
            db.add(MeetLink(meet_id=meet.id, label=label, url=url))
            changed = True
        if slug == "snow-much-fun-2026" and "Let It Snow" not in (meet.notes or ""):
            meet.notes = (
                "The gym sheet lists December 12/18-20/26 2026. ScoreKing posted this meet as Let It Snow. "
                "Meet Day maps that ScoreKing name back to Snow Much Fun and pulls Ella's scores from ScoreKing."
            )
            changed = True
    if changed:
        db.commit()


def refresh_ella_level(db: Session) -> None:
    ella = db.query(Gymnast).filter(Gymnast.name == "Ella Corbin").first()
    if not ella:
        return
    if ella.level in {"", "Xcel Bronze"} and ella.division in {"", "Jr B"}:
        ella.level = "Xcel Silver"
        ella.division = "First year"
        ella.bio = (
            "Ella trains and competes with Carolina Gymnastics Academy in Wilmington, NC. "
            "She was Xcel Bronze last season and is first-year Xcel Silver this year, on the "
            "CGA team schedule for the 2026-27 AAU qualifiers, state, and regionals."
        )
        db.commit()


def ensure_events(db: Session) -> None:
    gymnasts = db.query(Gymnast).all()
    meets = db.query(Meet).all()
    existing = {(row.meet_id, row.gymnast_id, row.kind) for row in db.query(MeetEvent).all()}
    created = False
    for meet in meets:
        for gymnast in gymnasts:
            for kind, _label, _short in EVENTS:
                key = (meet.id, gymnast.id, kind)
                if key not in existing:
                    db.add(MeetEvent(meet_id=meet.id, gymnast_id=gymnast.id, kind=kind))
                    created = True
    if created:
        db.commit()
