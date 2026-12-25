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
TABLES = ("person", "visit", "curve", "score", "healthy_step", "data_check", "model_result")


def save(connection: psycopg.Connection, recordings, scores, model, usual, results) -> None:
    visits = recordings.visits
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(TABLES_SQL.read_text(encoding="utf-8"))
        cursor.execute("truncate " + ", ".join(f"gait.{table}" for table in TABLES))

        def copy(table, columns, rows):
            with cursor.copy(f"copy gait.{table} ({', '.join(columns)}) from stdin") as out:
                for row in rows:
                    out.write_row(row)

        copy("person", ["person_id", "injury", "injured_side"], _people(visits))
        columns = ["visit_id", "person_id", "visit_date", "shoes", "insole", "pace", "readmission",
                   "steps", "left_ms", "right_ms"]
        copy("visit", columns, visits.assign(visit_date=visits.visit_date.dt.date)[columns].astype(object).itertuples(index=False))
        numbers = visits.visit_id.tolist()
        for leg, curves in (("left", recordings.left), ("right", recordings.right)):
            copy("curve", ["visit_id", "leg", "force"], ((n, leg, curve) for n, curve in zip(numbers, np.round(curves, 5).tolist())))
        long = scores.melt("visit_id", var_name="measure", value_name="value").astype(object)
        copy("score", ["visit_id", "measure", "value"], long.itertuples(index=False))
        copy("healthy_step", ["point", "base", "pace", "pace_squared", "barefoot", "spread_base", "spread_pace",
                              "usual_average", "usual_spread"],
             ([point, *row] for point, row in enumerate(np.vstack([model.average, model.spread, usual]).T.tolist())))
        copy("data_check", ["position", "name", "found", "action"],
             ([i, c.name, c.found, c.action] for i, c in enumerate(recordings.checks)))
        copy("model_result", ["position", *(field.name for field in fields(Result))], ([i, *astuple(r)] for i, r in enumerate(results)))
        cursor.execute("insert into gait.load_run (fastest_ms, slowest_ms) values (%s, %s)", model.limits)
        for table in TABLES:
            cursor.execute(f"analyze gait.{table}")


def _people(visits):
    for person_id, rows in visits.groupby("person_id"):
        if rows.injury.nunique() > 1:
            raise ValueError(f"Person {person_id} has more than one injury group")
        sides = rows.injured_side.dropna().unique()
        yield int(person_id), rows.injury.iloc[0], sides[0] if len(sides) == 1 else None
