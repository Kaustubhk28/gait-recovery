"""
What a healthy step looks like at any walking pace.

People press on the ground differently when they walk faster. The 211 healthy
people in GaitRec were recorded at three paces, so for every point of a step this
learns the average healthy force, and how much healthy people differ, as a
function of how long the foot stays on the ground. A patient can then be compared
with healthy people walking at the same pace.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

COMPARED = slice(5, 96)          # the first and last points are mostly noise
SPREAD_FROM_MISS = 1.2533        # average miss to standard deviation, for a normal distribution
FOLDS = 5


def scaled_pace(ms: np.ndarray, limits) -> np.ndarray:
    return (np.clip(ms, *limits) - 700) / 100


@dataclass(frozen=True)
class HealthySteps:
    average: np.ndarray          # 4 x 101: base, pace, pace squared, barefoot
    spread: np.ndarray           # 2 x 101: base, pace
    limits: tuple                # contact times (ms) covered by the healthy recordings

    @classmethod
    def learn(cls, curves, ms, barefoot, limits=None) -> "HealthySteps":
        limits = limits or tuple(float(x) for x in np.percentile(ms, [1, 99]))
        inputs = cls._inputs(scaled_pace(ms, limits), barefoot)
        average = np.linalg.lstsq(inputs, curves, rcond=None)[0]
        miss = np.abs(curves - inputs @ average)
        spread = np.linalg.lstsq(inputs[:, :2], miss, rcond=None)[0] * SPREAD_FROM_MISS
        return cls(average, spread, limits)

    @staticmethod
    def _inputs(pace, barefoot):
        return np.stack([np.ones_like(pace), pace, pace**2, np.asarray(barefoot, dtype=float)], axis=1)

    def expected(self, ms, barefoot):
        inputs = self._inputs(scaled_pace(np.asarray(ms, dtype=float), self.limits), barefoot)
        return inputs @ self.average, np.maximum(inputs[:, :2] @ self.spread, 0.01)

    def distance(self, curves, ms, barefoot) -> np.ndarray:
        """How far each curve is from healthy. About 1 is a typical healthy person."""
        average, spread = self.expected(ms, barefoot)
        return np.sqrt((((curves - average) / spread)[:, COMPARED] ** 2).mean(axis=1))


def score(recordings):
    """
    Four measures for every visit. In all of them, lower is better. Also returns the
    healthy model, the simpler comparison (average and spread) that ignores pace, and
    each healthy leg's distance, which normal.py turns into a normal range.
    """
    visits, left, right = recordings.visits, recordings.left, recordings.right
    left_ms, right_ms = visits.left_ms.to_numpy(), visits.right_ms.to_numpy()
    barefoot = (visits.shoes == "barefoot").to_numpy()
    healthy = np.flatnonzero(visits.injury == "healthy")
    both = lambda rows: (np.r_[left[rows], right[rows]], np.r_[left_ms[rows], right_ms[rows]], np.r_[barefoot[rows], barefoot[rows]])
    model = HealthySteps.learn(*both(healthy))

    # The simpler comparison: healthy people at their own pace, however fast the patient walks.
    own_pace = healthy[(visits.pace.to_numpy()[healthy] == "own pace")]
    usual = np.r_[left[own_pace], right[own_pace]]
    usual_average, usual_spread = usual = np.stack([usual.mean(axis=0), usual.std(axis=0)])
    ignoring_pace = lambda curves: np.sqrt((((curves - usual_average) / usual_spread)[:, COMPARED] ** 2).mean(axis=1))

    def injured_leg(on_left, on_right):
        side = visits.injured_side.to_numpy()
        return np.where(side == "left", on_left, np.where(side == "right", on_right, (on_left + on_right) / 2))

    scores = visits[["visit_id"]].copy()
    scores["contact_ms"] = injured_leg(left_ms, right_ms)
    scores["left_right"] = 100 * np.abs(left - right)[:, COMPARED].mean(axis=1)
    scores["pattern_any_pace"] = injured_leg(ignoring_pace(left), ignoring_pace(right))
    scores["pattern"] = injured_leg(model.distance(left, left_ms, barefoot), model.distance(right, right_ms, barefoot))

    # Healthy people are scored by a model that never saw them, or they would look too good.
    fold = visits.person_id.to_numpy() % FOLDS
    on_left, on_right = np.empty(len(visits)), np.empty(len(visits))
    for number in range(FOLDS):
        unseen = healthy[fold[healthy] == number]
        others = HealthySteps.learn(*both(healthy[fold[healthy] != number]), limits=model.limits)
        on_left[unseen] = others.distance(left[unseen], left_ms[unseen], barefoot[unseen])
        on_right[unseen] = others.distance(right[unseen], right_ms[unseen], barefoot[unseen])
    pattern = scores["pattern"].to_numpy().copy()
    pattern[healthy] = (on_left[healthy] + on_right[healthy]) / 2
    scores["pattern"] = pattern
    legs = pd.concat([visits.iloc[healthy][["visit_id", "person_id", "pace", "shoes"]].assign(leg=leg, ms=ms[healthy], distance=distance[healthy])
                      for leg, ms, distance in (("left", left_ms, on_left), ("right", right_ms, on_right))], ignore_index=True)
    return scores, model, usual, legs
