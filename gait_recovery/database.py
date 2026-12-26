"""
Saves the recordings and scores to Postgres in one transaction: if anything fails,
the database keeps the last good load.
"""
from dataclasses import astuple, fields
from pathlib import Path

import numpy as np
import psycopg

from .classifier import Result

TABLES_SQL = Path(__file__).parent / "tables.sql"
TABLES = ("gait.person", "gait.visit", "gait.curve", "gait.score", "gait.healthy_step", "gait.data_check", "gait.model_result", "gait.normal_limit",
          "gait.healthy_check", "gait.what_matters", "camera.recording", "camera.angle", "camera.motion", "camera.data_check", "camera.expert_model")


def save(connection: psycopg.Connection, recordings, scores, model, usual, results, normal, camera) -> None:
    visits = recordings.visits
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(TABLES_SQL.read_text(encoding="utf-8"))
        cursor.execute("truncate " + ", ".join(TABLES))

        def copy(table, columns, rows):
            with cursor.copy(f"copy {table} ({', '.join(columns)}) from stdin") as out:
                for row in rows:
                    out.write_row(row)

        copy("gait.person", ["person_id", "injury", "injured_side"], _people(visits))
        columns = ["visit_id", "person_id", "visit_date", "shoes", "insole", "pace", "readmission",
                   "steps", "left_ms", "right_ms"]
        copy("gait.visit", columns, visits.assign(visit_date=visits.visit_date.dt.date)[columns].astype(object).itertuples(index=False))
        numbers = visits.visit_id.tolist()
        for leg, curves in (("left", recordings.left), ("right", recordings.right)):
            copy("gait.curve", ["visit_id", "leg", "force"], ((n, leg, curve) for n, curve in zip(numbers, np.round(curves, 5).tolist())))
        long = scores.melt("visit_id", var_name="measure", value_name="value").astype(object)
        copy("gait.score", ["visit_id", "measure", "value"], long.itertuples(index=False))
        copy("gait.healthy_step", ["point", "base", "pace", "pace_squared", "barefoot", "spread_base", "spread_pace",
                              "usual_average", "usual_spread"],
             ([point, *row] for point, row in enumerate(np.vstack([model.average, model.spread, usual]).T.tolist())))
        copy("gait.data_check", ["position", "name", "found", "action"],
             ([i, c.name, c.found, c.action] for i, c in enumerate(recordings.checks)))
        copy("gait.model_result", ["position", *(field.name for field in fields(Result))], ([i, *astuple(r)] for i, r in enumerate(results)))
        copy("gait.normal_limit", ["visit_id", "value"], normal.limits.astype(object).itertuples(index=False))
        copy("gait.healthy_check", list(normal.checks), normal.checks.astype(object).itertuples(index=False))
        copy("gait.what_matters", ["position", "known", "miss"], ([i, *row] for i, row in enumerate(normal.factors)))

        numbered = list(enumerate(camera.recordings))
        columns = ["person_id", "movement", "leg", "repeat", "view", "frames", "seen", "used"]
        copy("camera.recording", ["recording_id", *columns, "expert_score"],
             ([n, *(getattr(r, c) for c in columns), camera.scores[r.person_id, r.movement, r.leg, r.repeat]] for n, r in numbered))
        copy("camera.angle", ["recording_id", "measure", "degrees"], ([n, *angle] for n, r in numbered if r.used for angle in r.angles.items()))
        copy("camera.motion", ["recording_id", "points"], ([n, r.points.ravel().tolist()] for n, r in numbered if r.used and r.view == "front"))
        copy("camera.data_check", ["position", "name", "found", "action"], ([i, c.name, c.found, c.action] for i, c in enumerate(camera.checks)))
        copy("camera.expert_model", ["movement", "recordings", "experts_agree", "model_agrees", "model_right", "most_common"], camera.model)
        cursor.execute("insert into gait.load_run (fastest_ms, slowest_ms) values (%s, %s)", model.limits)
        for table in TABLES:
            cursor.execute(f"analyze {table}")


def _people(visits):
    for person_id, rows in visits.groupby("person_id"):
        if rows.injury.nunique() > 1:
            raise ValueError(f"Person {person_id} has more than one injury group")
        sides = rows.injured_side.dropna().unique()
        yield int(person_id), rows.injury.iloc[0], sides[0] if len(sides) == 1 else None
