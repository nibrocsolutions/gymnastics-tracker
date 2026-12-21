# Meet Day

A phone-friendly gymnastics meet tracker for Ella Corbin and Carolina Gymnastics Academy in Wilmington, NC. Friends, family, and coaches can open each meet, watch vault, bars, beam, and floor clips, leave likes and cheers, and follow the score book.

Built the same way as the other Pi apps: one Python container, SQLite on a Docker volume, and a page served by that same container. Photos and videos go on a mounted drive.

Meet Day listens on **port 8093**. The other apps already use 8000 (government-tracker), 8081 (math-facts and trip-planner), 8083 (health-tracker), 8084 (pic-to-data), 8085 (wifi-monitor), 8088 (kinney-aviation), and 8092 (dolf-tracker).

## Quick start (Raspberry Pi or any Docker host)

The Pi already mounts the Seagate drive at `/mnt/seagate`. Meet Day stores photos, videos, and score screenshots in `/mnt/seagate/gymnastics`.

```bash
git clone https://github.com/nibrocsolutions/gymnastics-tracker.git
cd gymnastics-tracker
sudo mkdir -p /mnt/seagate/gymnastics
sudo chown -R 10001:10001 /mnt/seagate/gymnastics
docker compose up -d --build
```

On the phone, join the same Wi-Fi as the Pi and open `http://<pi-ip>:8093`.

Add it to the home screen (Safari: Share → Add to Home Screen, Chrome: menu → Add to Home screen) and it opens like an app.

### Useful commands

```bash
docker compose logs -f
git pull && docker compose up -d --build
docker compose down
```

`docker compose down` keeps the `gym-data` volume and the media folder. The SQLite file holds meets, scores, likes, and comments. The mounted drive holds the photos, videos, and score screenshots.

## What you can do

- Start with Ella Corbin, first-year Xcel Silver this season after Xcel Bronze last year, at Carolina Gymnastics Academy. Add a small profile picture next to her name from the home page. Add another gymnast from the home page dropdown and every meet gets Vault, Uneven Bars, Balance Beam, Floor Exercise, Award Ceremony, and Pictures with Friends, Family, and Coaches. Adding a gymnast also searches ScoreKing for that gymnast
- Open the 2026-27 team schedule from the gym sheet, with public meet pages, maps, and notes where the web listing differs from the sheet
- Upload iPhone photos and videos, including HEIC and MOV, from Safari or Chrome
- Like a clip and leave a cheer as a friend, family member, or coach
- Upload a score screenshot. Meet Day reads it with Tesseract on the Pi, then you confirm the numbers
- Pull scores from ScoreKing once a day, and every 30 minutes on meet dates. Use Check ScoreKing now for a manual search. Last season and this season are included. The first 2026-27 meet is listed on ScoreKing as Let It Snow and is saved here as Snow Much Fun
- See one meet's scores, and a separate score book for every meet that gymnast has competed
- Open Carolina Gymnastics Academy links, Team NC AAU, and public score pages

The first launch also keeps last season's It's Snow Much Fun! scores from public results, so the score book is not empty.

## Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
sudo apt-get install -y tesseract-ocr tesseract-ocr-eng ffmpeg libheif1
mkdir -p data media
DATA_DIR=./data MEDIA_DIR=./media uvicorn app.main:app --reload --host 0.0.0.0 --port 8093
```

Tests:

```bash
pytest
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATA_DIR` | `./data` locally, `/data` in Docker | SQLite directory |
| `MEDIA_DIR` | `./media` locally, `/media` in Docker | Photos, videos, and score screenshots |
| `MEDIA_HOST_PATH` | `/mnt/seagate/gymnastics` | Folder on the Pi Seagate drive, mounted at `/media` |
| `PORT` | `8093` | HTTP port |
| `MAX_UPLOAD_MB` | `400` | Largest photo or video |
| `PUBLIC_URL` | `http://localhost:8093` | Address shown in notes |
| `DATABASE_URL` | `sqlite:///{DATA_DIR}/meets.db` | Override the database |
| `SCORE_SYNC_ENABLED` | `true` | Search ScoreKing for new scores |
| `SCORE_SYNC_HOURS` | `24` | How often the ScoreKing search runs off meet dates |
| `SCORE_SYNC_MEET_MINUTES` | `30` | How often ScoreKing is checked on meet dates |
| `TZ` | `America/New_York` | Time zone used for meet-date checks |

The container user is uid 10001. The media folder on the drive has to be writable by that user.

## Notes

- Anyone who can open this address can upload, score, like, and comment. There is no password. Keep the port on your own network.
- Score reading stays on this machine. Screenshots are not sent to another service.
- ScoreKing search runs in the background at startup, once a day off meet dates, and every 30 minutes on meet dates. Check ScoreKing now runs the same search immediately. The Pi needs outbound internet for that check.
- iPhone Safari plays the phone's own MOV files. Some desktop Chrome builds need the clip saved as MP4.
- The image is the multi-arch `python:3.12-slim` image, so it runs on a 64-bit Raspberry Pi and on a normal PC.

## Project layout

```
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── main.py
│   ├── api/routes.py
│   ├── media.py
│   ├── ocr.py
│   ├── scoreking.py
│   ├── seed.py
│   ├── service.py
│   └── static/
└── tests/
```
