import numpy as np
import pandas as pd
import pytest

from gait_recovery import classifier
from gait_recovery.recordings import Recordings
from made_up import step


def world(patient_ms, limp, seed=3):
    """120 patients and 60 healthy people. The healthy ones walk at three paces."""
    random = np.random.default_rng(seed)
    rows, left, right = [], [], []
    def visit(person, injury, pace, ms, limp):
        level = random.normal(0, 0.02)
        rows.append({"visit_id": len(rows) + 1, "person_id": person, "visit_date": pd.Timestamp("2015-01-01"), "injury": injury,
                     "pace": pace, "shoes": "normal", "left_ms": ms, "right_ms": ms})
        for side, amount in ((left, limp), (right, limp * 0.2)):
            side.append(step(ms, amount) + level + random.normal(0, 0.01, 101))
    for person in range(120):
        visit(person, "knee", "own pace", random.normal(patient_ms, 25), limp)
    for person in range(200, 260):
        for pace, ms in (("own pace", 660), ("slow", 830), ("fast", 575)):
            visit(person, "healthy", pace, random.normal(ms, 25), 0)
    return {r.model: r for r in classifier.compare(Recordings(pd.DataFrame(rows), np.array(left), np.array(right)))}


@pytest.fixture(scope="module")
def only_slow():
    return world(patient_ms=780, limp=0)


@pytest.fixture(scope="module")
def slow_and_limping():
    return world(patient_ms=780, limp=0.8)


def test_when_patients_are_only_slow_the_simple_model_is_fooled(only_slow):
    simple = only_slow["ignoring pace"]
    assert simple.auc > 0.95                      # looks excellent
    assert simple.alarm_slow > 0.9                # but it learned "slow"


def test_when_patients_are_only_slow_the_matched_model_finds_nothing(only_slow):
    """There is no injury to find here, so anything well above 0.5 would mean a leak."""
    assert only_slow["both"].auc == pytest.approx(0.5, abs=0.12)


def test_a_real_limp_is_still_found_at_the_same_pace(slow_and_limping):
    matched = slow_and_limping["both"]
    assert matched.auc > 0.95 and matched.found > 0.9
    assert matched.alarm_slow < 0.35


def test_every_model_gets_the_same_allowance_for_false_alarms(slow_and_limping):
    for result in slow_and_limping.values():
        assert result.alarm_own == pytest.approx(0.10, abs=0.02)
        assert result.slow_low <= result.alarm_slow <= result.slow_high
        assert (result.patients, result.healthy) == (120, 60)


def test_uses_one_visit_per_patient_and_all_three_paces(example):
    visits = example["found"].visits
    patients, healthy = classifier._choose(visits)
    assert len(patients) == visits.person_id[patients].nunique() == 60
    assert (visits.visit_date[patients] == visits.visit_date.min()).all()
    assert healthy.shape == (30, 3)
    for column, pace in enumerate(classifier.PACES):
        assert (visits.pace[healthy[:, column]] == pace).all()
    assert all(visits.person_id[row].nunique() == 1 for row in healthy)
