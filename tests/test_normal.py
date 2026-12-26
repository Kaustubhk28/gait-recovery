import numpy as np
import pytest

import made_up
from gait_recovery import normal, recordings
from gait_recovery.normal import NormalRange


def test_range_holds_95_in_100_at_every_pace():
    random = np.random.default_rng(4)
    ms = random.uniform(500, 950, 4000)
    distance = np.exp(random.normal(0, 0.2, 4000) + ((ms - 700) / 300) ** 2)          # healthy people vary more when they walk oddly fast or slow
    usual = NormalRange.learn(distance, ms, (500, 950))
    for low, high in ((500, 600), (600, 750), (750, 950)):
        rows = (ms >= low) & (ms < high)
        assert (distance[rows] > usual.limit(ms[rows])).mean() == pytest.approx(0.05, abs=0.025)


def test_range_does_not_guess_beyond_the_paces_it_has_seen(example):
    usual = NormalRange.learn(example["legs"].distance, example["legs"].ms, example["model"].limits)
    slowest = example["model"].limits[1]
    assert usual.limit([slowest]) == usual.limit([slowest + 900])


def test_every_visit_gets_a_limit_and_every_healthy_leg_a_check(example):
    assert example["normal"].limits.visit_id.tolist() == example["found"].visits.visit_id.tolist()
    same, second = (example["normal"].checks[example["normal"].checks.lab == lab] for lab in ("first", "second"))
    assert len(same) == 30 * 3 * 2
    assert len(second) == 40 * 2 and second.person_id.nunique() == 40          # the first of two visits, both legs


def test_a_second_lab_with_different_steps_is_noticed(example, tmp_path):
    made_up.second_lab(tmp_path, odd=0.6)
    different = normal.work_out(example["found"], example["scores"], example["model"], example["legs"], recordings.read(tmp_path)).checks
    alarms = lambda checks: checks[checks.lab == "second"].outside.mean()
    assert alarms(example["normal"].checks) < 0.25
    assert alarms(different) > 0.8


def test_patients_are_never_mixed_into_the_second_lab(example):
    with pytest.raises(ValueError, match="only have healthy"):
        normal.work_out(example["found"], example["scores"], example["model"], example["legs"], example["found"])


def test_finds_what_changes_a_step(example):
    """The made-up steps depend on pace, and on nothing else about the person."""
    miss = dict(example["normal"].factors)
    assert list(miss) == ["Nothing", "Walking pace", "Shoes", "Sex", "Age"]
    assert miss["Walking pace"] < 0.7 * miss["Nothing"]
    assert abs(miss["Age"] - miss["Walking pace"]) < 0.3


def test_nothing_personal_is_read_for_patients(example):
    patients = example["found"].visits[example["found"].visits.injury != "healthy"]
    assert patients.age.isna().all() and patients.sex.isna().all()


def test_better_and_normal_are_counted_separately(database, example):
    rows = {injury: rest for injury, *rest in database.execute("select * from gait_results.normal_summary").fetchall()}
    patients, first, last, better, both = rows["all"]
    assert patients == 60 and both <= min(last, better)
    assert [sum(rows[i][n] for i in ("hip", "knee", "ankle", "heel")) for n in range(5)] == rows["all"]
    reached = dict(database.execute("select person_id, last_normal from gait_results.normal_progress").fetchall())
    story = example["story_of"]
    assert not any(reached[p] for p in reached if story[p] == made_up.WORSE)          # a strong limp is never normal
    assert sum(reached[p] for p in reached if story[p] == made_up.BETTER) > sum(reached[p] for p in reached if story[p] == made_up.STEADY) / 3
