import json
import os
from collections import Counter

import numpy as np
import psycopg
import pytest

from gait_recovery import classifier, dashboard, database as store, transform
from made_up import BETTER, FASTER, STEADY, WORSE


def verdicts(database, example, measure):
    out = {story: Counter() for story in (BETTER, FASTER, STEADY, WORSE)}
    for person, verdict in database.execute("select person_id, verdict from gait_results.progress where measure = %s", [measure]):
        out[example["story_of"][person]][verdict] += 1
    return out


def test_only_walking_faster_is_not_called_a_better_pattern(database, example):
    assert verdicts(database, example, "pattern_any_pace")[FASTER]["better"] >= 9        # fooled
    assert verdicts(database, example, "pattern")[FASTER]["better"] <= 1                 # not fooled
    assert verdicts(database, example, "contact_ms")[FASTER] == {"better": 10}


def test_real_changes_are_found_in_both_directions(database, example):
    found = verdicts(database, example, "pattern")
    assert found[BETTER] == {"better": 10}
    assert found[WORSE] == {"worse": 10}


def test_patients_who_do_not_change_are_mostly_left_alone(database, example):
    for measure in ("contact_ms", "left_right", "pattern_any_pace", "pattern"):
        assert verdicts(database, example, measure)[STEADY]["no clear change"] >= 26     # of 30


def test_change_limit_matches_the_same_sum_in_numpy(database):
    for measure, limit, pairs in database.execute("select measure, change_limit, pairs from gait_results.change_limit").fetchall():
        changes = np.array([row[0] for row in database.execute("select change from gait_results.weekly_change where measure = %s", [measure])])
        assert len(changes) == pairs == 60 * 4
        assert limit == pytest.approx(np.percentile(np.abs(changes - np.median(changes)), 95))


def test_summary_adds_up(database):
    rows = database.execute("select injury, measure, patients, better + no_clear_change + worse from gait_results.progress_summary").fetchall()
    assert all(patients == total for _, _, patients, total in rows)
    everyone = {m: n for i, m, n, _ in rows if i == "all"}
    assert set(everyone.values()) == {60}
    assert sum(n for i, m, n, _ in rows if m == "pattern" and i != "all") == 60


def test_pace_effect_adds_up(database):
    usual, still, lost, faster = database.execute("select * from gait_results.pace_effect").fetchone()
    assert usual == still + lost and faster <= lost and lost >= 9


def test_running_twice_changes_nothing(database, example):
    before = database.execute("select * from gait_results.progress order by person_id, measure").fetchall()
    store.save(database, example["found"], example["scores"], example["model"], example["usual"], example["results"])
    transform.build(os.environ["TEST_DATABASE_URL"])
    assert database.execute("select * from gait_results.progress order by person_id, measure").fetchall() == before


def test_a_failed_load_keeps_the_last_good_one(database, example):
    before = database.execute("select count(*), sum(value) from gait.score").fetchone()
    with pytest.raises(psycopg.errors.CheckViolation):
        store.save(database, example["found"], example["scores"].assign(pattern=-1.0), example["model"], example["usual"], example["results"])
    assert database.execute("select count(*), sum(value) from gait.score").fetchone() == before


def test_stops_when_dbt_finds_a_problem(database, example):
    database.execute("delete from gait.score where measure = 'pattern' and visit_id in (select min(visit_id) from gait_results.fair_visit)")
    try:
        with pytest.raises(transform.TransformFailed, match="every_fair_visit_has_every_score"):
            transform.build(os.environ["TEST_DATABASE_URL"])
    finally:
        store.save(database, example["found"], example["scores"], example["model"], example["usual"], example["results"])
        transform.build(os.environ["TEST_DATABASE_URL"])


def test_password_is_never_shown(database, capfd):
    url = os.environ["TEST_DATABASE_URL"]
    right = psycopg.conninfo.conninfo_to_dict(url)["password"]
    with pytest.raises(transform.TransformFailed) as stopped:
        transform.build(url.replace(f":{right}@", ":a-wrong-password@"))
    assert "a-wrong-password" not in str(stopped.value) + "".join(capfd.readouterr())


def test_dashboard_file_has_results_but_no_personal_details(database, tmp_path):
    dashboard.write(database, tmp_path / "data.js")
    text = (tmp_path / "data.js").read_text()
    assert text.startswith("window.GAIT = ") and text.endswith(";\n")
    data = json.loads(text[len("window.GAIT = "):-2])
    assert len(data["patients"]) == 60 and len(data["healthyStep"]) == 51
    assert [row[0] for row in data["models"]] == list(classifier.MODELS)
    patient = data["patients"][0]
    assert set(patient) == {"id", "injury", "side", "barefoot", "days", "scores", "verdicts", "first", "last"}
    assert patient["days"] == [0, 7, 14, 21, 28, 35]
    assert len(patient["scores"]) == 6 and all(len(row) == 4 for row in patient["scores"])
    assert "2015-" not in text and "body_mass" not in text


def test_dashboard_puts_the_injured_leg_first(database, example):
    data = dashboard.collect(database)
    found = example["found"]
    for patient in data["patients"][:4]:
        row = np.flatnonzero(found.visits.person_id == patient["id"])[0]
        injured = {"left": found.left, "right": found.right}[patient["side"]][row]
        assert np.allclose(np.array(patient["first"][0]) / 1000, injured[::2], atol=0.001)
        order = dict(database.execute("select measure, verdict from gait_results.progress where person_id = %s", [patient["id"]]).fetchall())
        assert patient["verdicts"] == [order[m][0] for m in dashboard.MEASURES]
