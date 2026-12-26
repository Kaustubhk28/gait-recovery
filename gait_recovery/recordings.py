"""
Reads force plate files into two tables: one row per person's visit, and the
average force curve of each leg for that visit. GaitRec and the Gutenberg Gait
Database use the same format on purpose, so both are read here.

The scaled files ("PRO") hold each step as 101 points, in multiples of body
weight. Scaling removes how long the step took, so that comes from the original
files ("RAW"), which have one reading every 4 milliseconds.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

STEP_KEY = ["SUBJECT_ID", "SESSION_ID", "TRIAL_ID"]
POINTS = 101
READINGS_PER_SECOND = 250

INJURY = {"HC": "healthy", "H": "hip", "K": "knee", "A": "ankle", "C": "heel"}
SIDE = {0: "left", 1: "right", 2: "both"}
SHOES = {0: "barefoot", 1: "normal", 2: "orthopedic"}
INSOLE = {0: "no", 1: "yes"}
PACE = {1: "slow", 2: "own pace", 3: "fast"}


class DataProblem(Exception):
    """The files are not what this pipeline expects, so it stops instead of guessing."""


@dataclass
class Check:
    name: str
    found: int
    action: str


@dataclass
class Recordings:
    visits: pd.DataFrame
    left: np.ndarray
    right: np.ndarray
    checks: list = field(default_factory=list)


def _coded(column: pd.Series, codes: dict, allow_missing: bool = False) -> pd.Series:
    out = column.map(codes)
    unknown = out.isna() & (column.notna() if allow_missing else True)
    if unknown.any():
        raise DataProblem(f"{column.name} has values with no known meaning: {sorted(column[unknown].astype(str).unique())[:5]}")
    return out


def read_visits(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path)
    needed = {"SUBJECT_ID", "SESSION_ID", "CLASS_LABEL", "AFFECTED_SIDE", "SHOD_CONDITION", "ORTHOPEDIC_INSOLE", "SPEED", "READMISSION", "SESSION_DATE", "AGE", "SEX"}
    if missing := needed - set(raw.columns):
        raise DataProblem(f"{path.name} is missing columns: {sorted(missing)}")
    if raw.SESSION_ID.duplicated().any():
        raise DataProblem("The same visit number appears twice")
    visits = pd.DataFrame({
        "visit_id": raw.SESSION_ID,
        "person_id": raw.SUBJECT_ID,
        "visit_date": pd.to_datetime(raw.SESSION_DATE.str[:10], format="%d.%m.%Y"),
        "injury": _coded(raw.CLASS_LABEL, INJURY),
        "injured_side": _coded(raw.AFFECTED_SIDE, SIDE, allow_missing=True),
        "shoes": _coded(raw.SHOD_CONDITION, SHOES),
        "insole": _coded(raw.ORTHOPEDIC_INSOLE, INSOLE, allow_missing=True).fillna("unknown"),
        "pace": _coded(raw.SPEED, PACE),
        "readmission": raw.READMISSION,
        # Only to test whether age and sex change a healthy step. Not read for patients, and never saved for anyone.
        "age": raw.AGE.where(raw.CLASS_LABEL == "HC"),
        "sex": raw.SEX.where(raw.CLASS_LABEL == "HC"),
    })
    if (visits.injured_side.isna() & (visits.injury != "healthy")).any():
        raise DataProblem("An injured person has no injured side recorded")
    return visits


def _read_steps(path: Path) -> pd.DataFrame:
    return pd.read_csv(path).drop(columns="DATASET_ID", errors="ignore").set_index(STEP_KEY).astype("float32")


def read_curves(path: Path) -> pd.DataFrame:
    steps = _read_steps(path)
    if steps.shape[1] != POINTS:
        raise DataProblem(f"{path.name} has {steps.shape[1]} points a step, not {POINTS}")
    if steps.index.duplicated().any():
        raise DataProblem(f"{path.name} has the same step twice")
    values = steps.to_numpy()
    if np.isnan(values).any():
        raise DataProblem(f"{path.name} has gaps in its curves")
    if values.min() < -0.1 or values.max() > 3:
        raise DataProblem(f"{path.name} has forces that aren't possible when walking")
    return steps


def read_contact_ms(path: Path) -> pd.Series:
    """How long the foot was on the ground in each step, in milliseconds."""
    steps = _read_steps(path)
    present = ~np.isnan(steps.to_numpy())
    readings = present.sum(axis=1)
    last = present.shape[1] - present[:, ::-1].argmax(axis=1)
    if (readings != last).any():
        raise DataProblem(f"{path.name} has gaps in the middle of a step")
    return pd.Series(readings * 1000 / READINGS_PER_SECOND, index=steps.index)


def read(folder: Path) -> Recordings:
    with ThreadPoolExecutor(4) as pool:
        left, right = (pool.submit(read_curves, folder / f"GRF_F_V_PRO_{side}.csv") for side in ("left", "right"))
        left_ms, right_ms = (pool.submit(read_contact_ms, folder / f"GRF_F_V_RAW_{side}.csv") for side in ("left", "right"))
        visits = read_visits(folder / "GRF_metadata.csv")
        left, right, left_ms, right_ms = left.result(), right.result(), left_ms.result(), right_ms.result()

    for other in (right, left_ms, right_ms):
        if not left.index.equals(other.index):
            raise DataProblem("The files do not list the same steps in the same order")
    steps = left.index.get_level_values("SESSION_ID")
    people = left.index.get_level_values("SUBJECT_ID")
    visits = visits.sort_values("visit_id").set_index("visit_id", drop=False)
    if set(steps) != set(visits.index):
        raise DataProblem("Some visits have no steps, or some steps have no visit")
    if (visits.person_id.reindex(steps).to_numpy() != people).any():
        raise DataProblem("A step and its visit name different people")

    position = visits.index.get_indexer(steps)
    count = np.bincount(position)

    def average(values):
        values = np.asarray(values, dtype=float).reshape(len(position), -1)
        return np.stack([np.bincount(position, column) for column in values.T], axis=1) / count[:, None]

    visits["steps"] = count
    visits["left_ms"] = average(left_ms)[:, 0]
    visits["right_ms"] = average(right_ms)[:, 0]
    visits = visits.reset_index(drop=True)
    return Recordings(visits, average(left), average(right), describe(visits))


def describe(visits: pd.DataFrame) -> list:
    """Things that are allowed but could mislead a comparison, and what is done about each."""
    hurt = visits[visits.injury != "healthy"]
    people = hurt.groupby("person_id")
    return [
        Check("Visits on the same day as another visit by the same patient", int(hurt.duplicated(["person_id", "visit_date"]).sum()),
              "Usually with and without an insole. One per day is compared."),
        Check("Patients whose shoes or insole change between visits",
              int((hurt.assign(setup=hurt.shoes + hurt.insole).groupby("person_id").setup.nunique() > 1).sum()),
              "Only visits in the patient's usual shoes and insole are compared."),
        Check("Patients with both sides injured", int((people.injured_side.first() == "both").sum()),
              "Left out of the progress results: there is no uninjured side."),
        Check("Patients whose injured side changes between visits", int((people.injured_side.nunique() > 1).sum()),
              "Left out of the progress results."),
        Check("Visits after a patient came back for a new stay", int((hurt.readmission > 0).sum()),
              "Left out of the progress results: a new stay is a new start."),
        Check("Visits where it isn't recorded whether an insole was worn", int((visits.insole == "unknown").sum()),
              "Only compared with the patient's other visits marked the same way."),
    ]
