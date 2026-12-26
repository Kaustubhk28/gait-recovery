import os

import made_up
import pytest

from gait_recovery import camera, classifier, healthy, normal, recordings


@pytest.fixture(scope="session")
def example(tmp_path_factory):
    made, story_of = made_up.clinic()
    folder = tmp_path_factory.mktemp("recordings")
    made.write(folder)
    found = recordings.read(folder)
    scores, model, usual, legs = healthy.score(found)
    made_up.second_lab(folder / "second_lab")
    usual_range = normal.work_out(found, scores, model, legs, recordings.read(folder / "second_lab"))
    squat = made_up.write_films(folder / "camera")
    return {"folder": folder, "found": found, "scores": scores, "model": model, "usual": usual, "legs": legs, "normal": usual_range, "squat": squat,
            "camera": camera.read(folder / "camera"), "results": classifier.compare(found), "story_of": story_of}


def save(connection, example, **changed):
    from gait_recovery import database as store
    parts = {**example, **changed}
    store.save(connection, *(parts[name] for name in ("found", "scores", "model", "usual", "results", "normal", "camera")))


@pytest.fixture(scope="session")
def database(example):
    """A throwaway database. The name must end in _test, so tests can never wipe real results."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("TEST_DATABASE_URL isn't set")
        pytest.skip("TEST_DATABASE_URL isn't set")
    import psycopg

    from gait_recovery import transform
    with psycopg.connect(url, autocommit=True) as connection:
        assert connection.info.dbname.endswith("_test"), "Tests only run on a database whose name ends in _test"
        connection.execute("drop schema if exists gait, camera, gait_results cascade")
        save(connection, example)
        transform.build(url)
        yield connection
