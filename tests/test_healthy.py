import numpy as np
import pytest

from gait_recovery.healthy import HealthySteps
from made_up import step


@pytest.fixture(scope="module")
def model():
    random = np.random.default_rng(1)
    ms = random.uniform(550, 900, 400)
    curves = np.stack([step(m) for m in ms]) + random.normal(0, 0.03, (400, 1)) + random.normal(0, 0.01, (400, 101))
    return HealthySteps.learn(curves, ms, np.zeros(400, bool))


@pytest.mark.parametrize("ms", [600, 700, 850])
def test_learns_the_healthy_step_at_every_pace(model, ms):
    average, _ = model.expected([ms], [False])
    assert np.abs(average[0] - step(ms)).max() < 0.02


def test_walking_faster_does_not_count_as_getting_healthier(model):
    ms = np.array([600.0, 850.0])
    fast, slow = model.distance(np.stack([step(600, 0.5), step(850, 0.5)]), ms, [False, False])
    healthy_fast, healthy_slow = model.distance(np.stack([step(600), step(850)]), ms, [False, False])
    assert healthy_fast < 0.5 and healthy_slow < 0.5
    assert fast > 1 and slow > 1          # further out than a typical healthy person


def test_a_worse_limp_scores_worse(model):
    curves = np.stack([step(700, limp) for limp in (0, 0.3, 0.6, 1)])
    scores = model.distance(curves, np.full(4, 700.0), np.zeros(4, bool))
    assert (np.diff(scores) > 0).all()


def test_does_not_guess_beyond_the_paces_it_has_seen(model):
    slowest = model.limits[1]
    assert np.array_equal(model.expected([slowest], [False])[0], model.expected([slowest + 700], [False])[0])


def test_barefoot_and_shoes_are_not_mixed_up():
    random = np.random.default_rng(2)
    ms, barefoot = random.uniform(550, 900, 400), np.arange(400) % 2 == 0
    curves = np.stack([step(m) for m in ms]) + 0.05 * barefoot[:, None] + random.normal(0, 0.01, (400, 101))
    model = HealthySteps.learn(curves, ms, barefoot)
    difference = model.expected([700], [True])[0] - model.expected([700], [False])[0]
    assert np.allclose(difference, 0.05, atol=0.01)


def test_healthy_people_are_scored_by_a_model_that_never_saw_them(example):
    found, scores, model = example["found"], example["scores"], example["model"]
    healthy = (found.visits.injury == "healthy").to_numpy()
    barefoot = np.zeros(healthy.sum(), bool)
    seen = (model.distance(found.left[healthy], found.visits.left_ms[healthy], barefoot)
            + model.distance(found.right[healthy], found.visits.right_ms[healthy], barefoot)) / 2
    assert scores.pattern[healthy].mean() > seen.mean()


def test_scores_use_the_injured_leg(example):
    visits, scores = example["found"].visits, example["scores"]
    for side in ("left", "right"):
        rows = visits.injured_side == side
        assert np.allclose(scores.contact_ms[rows], visits.loc[rows, f"{side}_ms"])
