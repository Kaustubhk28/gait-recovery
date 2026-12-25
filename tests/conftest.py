import os

import made_up
import pytest

from gait_recovery import classifier, healthy, recordings


@pytest.fixture(scope="session")
def example(tmp_path_factory):
    made, story_of = made_up.clinic()
    folder = tmp_path_factory.mktemp("recordings")
    made.write(folder)
    found = recordings.read(folder)
    scores, model, usual = healthy.score(found)
    return {"folder": folder, "found": found, "scores": scores, "model": model, "usual": usual, "results": classifier.compare(found), "story_of": story_of}


@pytest.fixture(scope="session")
def database(example):
    """A throwaway database. The name must end in _test, so tests can never wipe real results."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("TEST_DATABASE_URL isn't set")
        pytest.skip("TEST_DATABASE_URL isn't set")
    import psycopg

    from gait_recovery import database as store, transform
    with psycopg.connect(url, autocommit=True) as connection:
        assert connection.info.dbname.endswith("_test"), "Tests only run on a database whose name ends in _test"
        connection.execute("drop schema if exists gait, gait_results cascade")
        store.save(connection, example["found"], example["scores"], example["model"], example["usual"], example["results"])
        transform.build(url)
        yield connection
