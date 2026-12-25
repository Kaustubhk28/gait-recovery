"""
Would machine learning be fooled by walking pace too?

Trains a model to tell injured patients from healthy people, then asks what it
says about the same healthy people when they simply walk slowly. If it calls them
injured, it has partly learned "slow" instead of "injured".

Every person is scored only by models that never saw them, on any visit.
"""
from dataclasses import dataclass

import numpy as np
from joblib import Parallel, delayed
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .healthy import HealthySteps

PACES = ("own pace", "slow", "fast")
POINTS = slice(5, 96, 3)
FOLDS, REPEATS = 5, 5
ALARMS = 0.10                    # every model may flag 1 in 10 healthy people at their own pace

# name: (healthy people's paces used in training, compare with healthy steps at the same pace)
MODELS = {
    "ignoring pace": (1, False),
    "also trained on slow and fast walkers": (3, False),
    "steps compared at the same pace": (1, True),
    "both": (3, True),
}


@dataclass
class Result:
    model: str
    patients: int
    healthy: int
    auc: float                   # chance of ranking a patient above a healthy person
    found: float                 # share of patients flagged
    alarm_own: float             # share of healthy people flagged, at each pace
    alarm_slow: float
    alarm_fast: float
    slow_low: float              # 95% range for alarm_slow, from resampling people
    slow_high: float


def compare(recordings) -> list:
    patients, healthy = _choose(recordings.visits)
    rows = np.r_[patients, healthy.ravel()]
    data = (recordings.left[rows], recordings.right[rows], recordings.visits.left_ms.to_numpy()[rows],
            recordings.visits.right_ms.to_numpy()[rows], (recordings.visits.shoes == "barefoot").to_numpy()[rows])
    runs = Parallel(n_jobs=4)(delayed(_one_split)(seed, len(patients), len(healthy), *data) for seed in range(REPEATS))
    return [_summary(name, [run[name] for run in runs]) for name in MODELS]


def _choose(visits):
    """Each patient's first visit, and one visit at each pace for every healthy person."""
    visits = visits.reset_index(drop=True)
    hurt = visits.injury != "healthy"
    patients = visits[hurt].sort_values(["person_id", "visit_date", "visit_id"]).drop_duplicates("person_id").index
    healthy = visits[~hurt].assign(row=visits.index[~hurt]).sort_values(["shoes", "visit_id"], ascending=[False, True])
    healthy = healthy.drop_duplicates(["person_id", "pace"]).pivot(index="person_id", columns="pace", values="row")
    return patients.to_numpy(), healthy[list(PACES)].dropna().to_numpy(dtype=int)


def _shape(left, right):
    """Which side is injured must not leak in, so the legs are described together: their average and their gap."""
    return np.c_[(left + right)[:, POINTS] / 2, np.abs(left - right)[:, POINTS]]


def _one_split(seed, patients, people, left, right, left_ms, right_ms, barefoot):
    healthy = patients + np.arange(people * 3).reshape(people, 3)
    label = np.r_[np.ones(patients), np.zeros(people)]
    raw = _shape(left, right)
    scores = {name: (np.empty(patients), np.empty((people, 3))) for name in MODELS}
    for train, test in StratifiedKFold(FOLDS, shuffle=True, random_state=seed).split(label, label):
        hurt_train, hurt_test = train[train < patients], test[test < patients]
        well_train, well_test = healthy[train[train >= patients] - patients], test[test >= patients] - patients

        rows = well_train.ravel()
        steps = HealthySteps.learn(np.r_[left[rows], right[rows]], np.r_[left_ms[rows], right_ms[rows]], np.r_[barefoot[rows], barefoot[rows]])
        from_healthy = lambda curves, ms: (lambda average, spread: (curves - average) / spread)(*steps.expected(ms, barefoot))
        same_pace = _shape(from_healthy(left, left_ms), from_healthy(right, right_ms))

        for name, (paces, matched) in MODELS.items():
            inputs, well = same_pace if matched else raw, well_train[:, :paces].ravel()
            model = make_pipeline(StandardScaler(), PCA(15), LogisticRegression(class_weight="balanced", max_iter=2000))
            model.fit(inputs[np.r_[hurt_train, well]], np.r_[np.ones(len(hurt_train)), np.zeros(len(well))])
            scores[name][0][hurt_test] = model.decision_function(inputs[hurt_test])
            scores[name][1][well_test] = model.decision_function(inputs[healthy[well_test].ravel()]).reshape(-1, 3)
    return scores


def _summary(name, runs) -> Result:
    auc, found, alarms = [], [], []
    for hurt, well in runs:
        limit = np.quantile(well[:, 0], 1 - ALARMS)
        auc.append(roc_auc_score(np.r_[np.ones(len(hurt)), np.zeros(len(well))], np.r_[hurt, well[:, 0]]))
        found.append((hurt > limit).mean())
        alarms.append(well > limit)
    per_person = np.mean(alarms, axis=0)
    slow = per_person[:, PACES.index("slow")]
    resampled = np.random.default_rng(0).choice(slow, (2000, len(slow))).mean(axis=1)
    return Result(name, len(runs[0][0]), len(per_person), float(np.mean(auc)), float(np.mean(found)),
                  *per_person.mean(axis=0).tolist(), *np.percentile(resampled, [2.5, 97.5]).tolist())
