import os
from pathlib import Path

TEST_ROOT = Path("/tmp/meet-day-tests")
DATA = TEST_ROOT / "data"
MEDIA = TEST_ROOT / "media"
DATA.mkdir(parents=True, exist_ok=True)
MEDIA.mkdir(parents=True, exist_ok=True)
os.environ["DATA_DIR"] = str(DATA)
os.environ["MEDIA_DIR"] = str(MEDIA)
os.environ["DATABASE_URL"] = f"sqlite:///{DATA / 'meets.db'}"
os.environ["SCORE_SYNC_ENABLED"] = "false"
