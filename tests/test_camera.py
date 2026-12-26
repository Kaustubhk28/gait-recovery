import json
import shutil

import numpy as np
import pytest

import made_up
from gait_recovery import camera, dashboard
from gait_recovery.recordings import DataProblem

NAME = "Skeleton data/Front/front_s07_{}_20210522141451_e2.json"


def read(test, **peak):
    return camera.read_one(NAME.format(test), made_up.film(peak))


@pytest.mark.parametrize("test, peak, reach, lean", [
    ("m01", {"knees": (120, 120), "lean": 20}, 120, 20),
    ("m01", {"knees": (130, 110), "lean": 5}, 120, 5),
    ("m03", {"hips": (95, 0), "lean": 0}, 95, 0),
    ("m04", {"hips": (0, 95), "lean": 0}, 95, 0),
    ("m05", {"knees": (100, 60), "lean": 10}, 100, 10),
    ("m06", {"knees": (60, 100), "lean": 10}, 100, 10),
])
def test_measures_the_angles_we_put_in(test, peak, reach, lean):
    found = read(test, **peak)
    assert (found.person_id, found.repeat, found.view) == (7, 2, "front")
    assert found.angles["reach"] == pytest.approx(reach, abs=2)
    assert found.angles["lean"] == pytest.approx(lean, abs=1)


def test_a_point_that_jumps_for_a_moment_changes_nothing():
    film = json.loads(made_up.film({"knees": (100, 100)}))
    points = film["frames"][10]["bodies"][0]["joint_positions"]
    points[20] = points[18]                                   # the ankle lands on the hip, which looks like a fully bent knee
    assert camera.read_one(NAME.format("m01"), json.dumps(film).encode()).angles["reach"] == pytest.approx(100, abs=2)


def test_the_moment_that_was_measured_is_in_the_picture():
    found = read("m01", knees=(120, 120))
    hip, knee, ankle = (found.points[:, camera.DRAWN.index(j)].astype(float) for j in camera.LEFT)
    drawn = 180 - camera._between(hip - knee, ankle - knee)
    assert drawn.max() == pytest.approx(found.angles["reach"], abs=1)


def test_losing_the_person_means_the_recording_is_not_used(example):
    lost = [r for r in example["camera"].recordings if not r.used]
    assert [(r.person_id, r.movement, r.view, r.angles) for r in lost] == [(1, "squat", "side", None)]
    assert example["camera"].checks[0].found == 1


def test_only_the_standing_tests_are_read(example):
    assert len(example["camera"].recordings) == 24 * 5 * 2 * 2
    assert {r.movement for r in example["camera"].recordings} == {"squat", "hurdle step", "lunge"}


def test_stops_on_two_people_or_missing_points():
    film = json.loads(made_up.film({"knees": (90, 90)}))
    film["frames"][3]["bodies"] *= 2
    with pytest.raises(DataProblem, match="more than one person"):
        camera.read_one(NAME.format("m01"), json.dumps(film).encode())
    film = json.loads(made_up.film({"knees": (90, 90)}))
    for frame in film["frames"]:
        frame["bodies"][0]["joint_positions"].pop()
    with pytest.raises(DataProblem, match="32 points"):
        camera.read_one(NAME.format("m01"), json.dumps(film).encode())


def test_stops_when_the_archive_is_damaged(example, tmp_path):
    folder = shutil.copytree(example["folder"] / "camera", tmp_path / "camera")
    (folder / "skeletons.rar").write_bytes(b"this is not an archive")
    with pytest.raises((DataProblem, OSError, camera.tarfile.TarError)):
        camera.read(folder)


def test_stops_on_a_score_that_cannot_be(tmp_path):
    (tmp_path / "scores.json").write_text('{"s01": {"m01": {"e1": [1, 2, 7]}}}')
    with pytest.raises(DataProblem, match="0 to 3"):
        camera.read_scores(tmp_path / "scores.json")


def test_normal_range_matches_the_same_sum_in_numpy(database, example):
    people, low, middle, high, change = database.execute("""select people, low, middle, high, real_change from gait_results.normal_angle
        where movement = 'squat' and measure = 'reach' and view = 'front'""").fetchone()
    tries = {}
    for r in example["camera"].recordings:
        if r.movement == "squat" and r.view == "front":
            tries.setdefault(r.person_id, []).append(r.angles["reach"])
    assert people == 24
    assert [low, middle, high] == pytest.approx(np.percentile([np.mean(t) for t in tries.values()], [5, 50, 95]))
    assert change == pytest.approx(1.96 * np.sqrt(2 * np.mean([np.var(t, ddof=1) for t in tries.values()])))
    assert middle == pytest.approx(np.median(list(example["squat"].values())), abs=2)


def test_the_two_cameras_are_compared_person_by_person(database):
    rows = {movement: rest for movement, *rest in database.execute("select movement, pairs, typical_gap, average_gap, too_far from gait_results.camera_position where measure = 'reach'").fetchall()}
    assert [rows[m][0] for m in ("squat", "hurdle step", "lunge")] == [24, 48, 48]
    assert rows["squat"][1:3] == pytest.approx([10, 10], abs=1)
    assert rows["squat"][3] > 20          # 10 degrees apart, when 8 would already be a real change


def test_page_data_shows_the_try_closest_to_the_average(database):
    data = dashboard.collect_camera(database)
    assert len(data["people"]) == 24 * 5
    assert {len(p["motion"]) for p in data["people"]} == {camera.MOMENTS * len(camera.DRAWN) * 3}
    assert {(row[0], row[1]) for row in data["range"]} == {(m, a) for m in ("squat", "hurdle step", "lunge") for a in ("reach", "lean")}
    assert sum(len(row[2]) for row in data["experts"]) == 24 * 5 * 2
