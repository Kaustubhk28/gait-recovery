"""
What counts as normal, and how far that can be trusted.

healthy.py measures how far a step is from the healthy average. Healthy people aren't
all average, so this finds the distance that 95 in 100 of their steps stay under, at
every walking pace. It then tries that range on healthy people from a second lab, and
asks what else about a person changes a healthy step.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import QuantileRegressor

from .healthy import COMPARED, HealthySteps, scaled_pace

INSIDE = 0.95
FOLDS = 10


@dataclass(frozen=True)
class NormalRange:
    curve: QuantileRegressor
    paces: tuple                 # contact times (ms) covered by the healthy recordings

    @classmethod
    def learn(cls, distance, ms, paces) -> "NormalRange":
        curve = QuantileRegressor(quantile=INSIDE, alpha=0, solver="highs")
        return cls(curve.fit(cls._inputs(ms, paces), np.log(distance)), paces)

    @staticmethod
    def _inputs(ms, paces):
        pace = scaled_pace(np.asarray(ms, dtype=float), paces)
        return np.stack([pace, pace**2], axis=1)

    def limit(self, ms) -> np.ndarray:
        return np.exp(self.curve.predict(self._inputs(ms, self.paces)))


@dataclass
class Normal:
    limits: pd.DataFrame         # for every visit, the distance that still counts as normal at that pace
    checks: pd.DataFrame         # healthy legs from both labs, and whether each fell outside the range
    factors: list                # (what is known about the person, how far off the expected step still is)


def work_out(recordings, scores, model: HealthySteps, legs: pd.DataFrame, second_lab) -> Normal:
    normal = NormalRange.learn(legs.distance, legs.ms, model.limits)
    limits = pd.DataFrame({"visit_id": scores.visit_id, "value": normal.limit(scores.contact_ms)})
    return Normal(limits, pd.concat([_same_lab(legs, model), _second_lab(second_lab, model, normal)], ignore_index=True), what_matters(recordings, model))


def _same_lab(legs, model) -> pd.DataFrame:
    """Each healthy person is checked against a range that never saw them."""
    outside, fold = np.empty(len(legs), bool), legs.person_id.to_numpy() % FOLDS
    for number in range(FOLDS):
        unseen = fold == number
        others = NormalRange.learn(legs.distance[~unseen], legs.ms[~unseen], model.limits)
        outside[unseen] = legs.distance[unseen] > others.limit(legs.ms[unseen])
    return _check("first", legs, outside)


def _second_lab(recordings, model, normal) -> pd.DataFrame:
    visits = recordings.visits
    if (visits.injury != "healthy").any():
        raise ValueError("The second lab should only have healthy people")
    first = np.flatnonzero(~visits.sort_values(["person_id", "visit_date", "visit_id"]).person_id.duplicated().sort_index())
    barefoot = (visits.shoes == "barefoot").to_numpy()[first]
    parts = []
    for leg, curves in (("left", recordings.left), ("right", recordings.right)):
        ms = visits[f"{leg}_ms"].to_numpy()[first]
        outside = model.distance(curves[first], ms, barefoot) > normal.limit(ms)
        parts.append(_check("second", visits.iloc[first].assign(leg=leg), outside))
    return pd.concat(parts, ignore_index=True)


def _check(lab, rows, outside) -> pd.DataFrame:
    return pd.DataFrame({"lab": lab, "visit_id": rows.visit_id.to_numpy(), "person_id": rows.person_id.to_numpy(), "leg": rows.leg.to_numpy(),
                         "barefoot": (rows.shoes == "barefoot").to_numpy(), "own_pace": (rows.pace == "own pace").to_numpy(), "outside": outside})


def what_matters(recordings, model) -> list:
    """
    Predicts healthy people's steps knowing more and more about them. If age mattered,
    adding it would bring the prediction closer. Each person is predicted from the others.
    """
    healthy = np.flatnonzero(recordings.visits.injury == "healthy")
    visits = recordings.visits.iloc[healthy]
    curves = (recordings.left[healthy] + recordings.right[healthy]) / 2
    pace = scaled_pace(((visits.left_ms + visits.right_ms) / 2).to_numpy(), model.limits)
    age = (visits.age.to_numpy(dtype=float) - 30) / 10
    known = {"Nothing": [np.ones(len(visits))], "Walking pace": [pace, pace**2], "Shoes": [visits.shoes == "barefoot"],
             "Sex": [visits.sex], "Age": [age, age**2]}
    fold, inputs, out = visits.person_id.to_numpy() % FOLDS, [], []
    for name, columns in known.items():
        inputs += [np.asarray(column, dtype=float) for column in columns]
        table, miss = np.stack(inputs, axis=1), np.empty(len(visits))
        for number in range(FOLDS):
            unseen = fold == number
            learned = np.linalg.lstsq(table[~unseen], curves[~unseen], rcond=None)[0]
            miss[unseen] = np.sqrt(((curves[unseen] - table[unseen] @ learned)[:, COMPARED] ** 2).mean(axis=1))
        out.append((name, 100 * float(pd.Series(miss).groupby(visits.person_id.to_numpy()).mean().mean())))
    return out
