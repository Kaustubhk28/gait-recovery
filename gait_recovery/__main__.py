"""
python -m gait_recovery download   get the recordings (about 780 MB, once)
python -m gait_recovery load       check and score them, test the models, and save it all to Postgres
python -m gait_recovery decide     run dbt: who is clearly better, with its tests
python -m gait_recovery export     write the dashboard's data file from Postgres
python -m gait_recovery all        all four
"""
import os
import sys
import time
from pathlib import Path

import psycopg

from . import classifier, dashboard, database, download, healthy, recordings, transform

ROOT = Path(__file__).parent.parent


def main(arguments) -> int:
    step = arguments[0] if len(arguments) == 1 else ""
    if step not in ("download", "load", "decide", "export", "all"):
        print(__doc__.strip())
        return 2
    folder = Path(os.environ.get("RECORDINGS_FOLDER", ROOT / "data" / "raw"))
    if step in ("download", "all"):
        download.download(folder)
    if step == "download":
        return 0
    if not os.environ.get("DATABASE_URL"):
        print("DATABASE_URL isn't set. Docker sets it for you: see the README.")
        return 2
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection:
        if step in ("load", "all"):
            started = time.monotonic()
            found = recordings.read(folder)
            scores, model, usual = healthy.score(found)
            results = classifier.compare(found)
            database.save(connection, found, scores, model, usual, results)
            print(f"Saved {len(found.visits):,} visits by {found.visits.person_id.nunique():,} people "
                  f"in {time.monotonic() - started:.0f} seconds")
            for check in found.checks:
                print(f"  {check.found:>5,}  {check.name}")
            for r in results:
                print(f"  Model, {r.model}: finds {r.found:.0%} of patients, calls {r.alarm_slow:.0%} of healthy slow walkers injured")
        if step in ("decide", "all"):
            transform.build(os.environ["DATABASE_URL"])
        if step in ("export", "all"):
            target = Path(os.environ.get("DASHBOARD_DATA", ROOT / "dashboard" / "data.js"))
            print(f"Wrote {target.name}, {dashboard.write(connection, target) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
