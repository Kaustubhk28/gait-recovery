"""
Movement tests filmed by a Microsoft Azure Kinect, a depth camera that finds 32
points on the body with no markers or suit.

Turns each recording into two angles: how far the person moved, and how much they
leaned. Then asks whether a model could give the scores that human experts gave.

Only the three standing tests are used. In the floor tests the camera often loses the
person, and in the shoulder test the hands go behind the back.
"""
import json
import os
import re
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import cohen_kappa_score
from sklearn.model_selection import StratifiedGroupKFold

from .recordings import Check, DataProblem

# the dataset's name for each test: (movement, the leg that does the work)
TESTS = {"m01": ("squat", "both"), "m03": ("hurdle step", "left"), "m04": ("hurdle step", "right"),
         "m05": ("lunge", "left"), "m06": ("lunge", "right")}
NAME = re.compile(r"(front|side)_s(\d+)_(m\d+)_\d+_e(\d)\.json$")

PELVIS, NECK = 0, 3
LEFT, RIGHT = (18, 19, 20), (22, 23, 24)          # hip, knee, ankle
SHOULDERS, WRISTS = [5, 12], [7, 14]
DRAWN = (0, 3, 26, 5, 6, 7, 12, 13, 14, 18, 19, 20, 21, 22, 23, 24, 25)          # the points the dashboard draws
DOWN = np.array([0.0, 1.0, 0.0])                  # the camera stands level, so its own "down" is used

FEWEST_FRAMES, SEEN = 30, 0.9                     # one second, and the share of frames that show the person
MOMENTS = 24                                      # how many moments of each movement the dashboard gets
UNIT = 5                                          # millimetres
FOLDS, REPEATS = 5, 3


@dataclass
class Recording:
    person_id: int
    movement: str
    leg: str
    repeat: int
    view: str
    frames: int
    seen: float                  # share of frames that show the person
    used: bool
    angles: dict | None = None   # degrees: "reach" and "lean"
    points: np.ndarray | None = None      # MOMENTS x DRAWN x 3
    shape: np.ndarray | None = None       # what the model sees


@dataclass
class Camera:
    recordings: list
    scores: dict                 # (person, movement, leg, repeat): the middle one of three experts' scores
    model: list                  # one row per movement: see like_the_experts
    checks: list


def read(folder: Path) -> Camera:
    recordings = Parallel(n_jobs=4, pre_dispatch="2*n_jobs")(delayed(read_one)(name, body) for name, body in _files(folder / "skeletons.rar"))
    if not recordings:
        raise DataProblem("The camera archive has none of the expected recordings")
    recordings.sort(key=lambda r: (r.person_id, r.movement, r.leg, r.view, r.repeat))
    every_score = read_scores(folder / "expert_scores.json")
    scores = {key: int(np.median(three)) for key, three in every_score.items()}
    if unknown := [r for r in recordings if _key(r) not in scores]:
        raise DataProblem(f"{len(unknown)} recordings have no expert score")
    return Camera(recordings, scores, like_the_experts(recordings, every_score), describe(recordings, every_score))


def _key(r):
    return r.person_id, r.movement, r.leg, r.repeat


def _files(archive: Path):
    """The recordings we need, one at a time, without unpacking the archive. Python can't read RAR, but bsdtar can."""
    program = shutil.which("bsdtar") or (r"C:\Windows\System32\tar.exe" if os.name == "nt" else None)
    if not program:
        raise DataProblem("bsdtar isn't installed. It comes with the Docker image, or as the package libarchive-tools.")
    wanted = [part for test in TESTS for part in ("--include", f"*_{test}_*.json")]
    with subprocess.Popen([program, "-cf", "-", *wanted, f"@{archive.name}"], cwd=archive.parent, stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout, mode="r|") as files:
            for entry in files:
                if entry.isfile():
                    yield entry.name, files.extractfile(entry).read()
        process.stdout.read()
    if process.returncode:
        raise DataProblem("The camera archive can't be read")


def read_scores(path: Path) -> dict:
    out = {}
    for person, tests in json.loads(path.read_text()).items():
        for test, repeats in tests.items():
            for repeat, three in repeats.items() if test in TESTS else ():
                if len(three) != 3 or not set(three) <= {0, 1, 2, 3}:
                    raise DataProblem(f"{path.name} has a score that isn't three numbers from 0 to 3")
                out[int(person[1:]), *TESTS[test], int(repeat[1:])] = three
    return out


def read_one(name: str, body: bytes) -> Recording:
    match = NAME.search(name)
    if not match:
        raise DataProblem(f"Unexpected file name: {name}")
    view, person, test, repeat = match.groups()
    frames = [frame["bodies"] for frame in json.loads(body)["frames"]]
    movement, leg = TESTS[test]
    if any(len(bodies) > 1 for bodies in frames):
        raise DataProblem(f"{name} shows more than one person")
    points = np.array([bodies[0]["joint_positions"] for bodies in frames if bodies], dtype=float)
    seen = len(points) / len(frames) if frames else 0.0
    out = Recording(int(person), movement, leg, int(repeat), view, len(frames), seen,
                    used=len(points) >= FEWEST_FRAMES and seen >= SEEN)
    if out.used:
        if points.shape[1:] != (32, 3) or not np.isfinite(points).all():
            raise DataProblem(f"{name} doesn't have 32 points in every frame")
        points = _smooth(points)
        lines = _angles(points, working=RIGHT if leg == "right" else LEFT, other=LEFT if leg == "right" else RIGHT)
        moment = int(np.argmax(lines["lifted"] if movement == "hurdle step" else lines["knees"]))
        reach = {"squat": "knees", "hurdle step": "lifted", "lunge": "front knee"}[movement]
        out.angles = {"reach": float(lines[reach][moment]), "lean": float(lines["lean"][moment])}
        out.points = _moments(points, moment)
        out.shape = np.array([summary(line) for line in (*lines.values(), *_posture(points)) for summary in (np.min, np.max, np.std)])
    return out


def _smooth(points, width=5):
    """The middle value of five frames, so a point that jumps for a moment can't set the result."""
    padded = np.pad(points, ((width // 2, width // 2), (0, 0), (0, 0)), mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, width, axis=0), axis=-1)


def _between(a, b):
    cosine = (a * b).sum(axis=-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1))
    return np.degrees(np.arccos(np.clip(cosine, -1, 1)))


def _angles(points, working, other) -> dict:
    """Degrees at every frame. A straight knee is 0, and so is a thigh in line with the back."""
    at = lambda joint: points[:, joint]
    knee = lambda leg: 180 - _between(at(leg[0]) - at(leg[1]), at(leg[2]) - at(leg[1]))
    back = at(NECK) - at(PELVIS)
    hip = lambda leg: _between(at(leg[1]) - at(leg[0]), -back)
    return {"front knee": knee(working), "back knee": knee(other), "knees": (knee(working) + knee(other)) / 2,
            "lifted": hip(working), "standing": hip(other), "lean": _between(back, -DOWN),
            "sideways": np.degrees(np.arctan2(np.abs(back[:, 0]), -back[:, 1]))}


def _posture(points):
    """What else the experts look at: arms held up, knees over the feet, and level hips. In back lengths, so height doesn't matter."""
    back = np.median(np.linalg.norm(points[:, NECK] - points[:, PELVIS], axis=1))
    apart = lambda a, b: np.linalg.norm((points[:, a] - points[:, b])[:, [0, 2]], axis=1) / back
    return [(points[:, SHOULDERS, 1] - points[:, WRISTS, 1]).mean(axis=1) / back, apart(LEFT[1], RIGHT[1]), apart(LEFT[2], RIGHT[2]),
            np.abs(points[:, LEFT[0], 1] - points[:, RIGHT[0], 1]) / back]


def _moments(points, moment):
    """Evenly spaced moments, always including the one that was measured. Placed around where the person started, feet on the floor."""
    chosen = np.linspace(0, len(points) - 1, MOMENTS).round().astype(int)
    chosen[np.abs(chosen - moment).argmin()] = moment
    start = np.array([points[0, PELVIS, 0], points[0, :, 1].max(), points[0, PELVIS, 2]])
    return ((points[chosen][:, DRAWN] - start) / UNIT).round().astype(int)


def like_the_experts(recordings, scores) -> list:
    """
    Could a model score these tests like an expert? It sees the front camera's angles
    and posture, and is tested on people it never saw. Agreement (weighted kappa) is 0 for
    guessing and 1 for perfect, and the experts are compared with each other the same way.
    """
    out = []
    for movement in dict.fromkeys(name for name, _ in TESTS.values()):
        rows = [r for r in recordings if r.used and r.view == "front" and r.movement == movement]
        inputs, people = np.stack([r.shape for r in rows]), np.array([r.person_id for r in rows])
        experts = np.array([scores[_key(r)] for r in rows])
        truth = np.median(experts, axis=1).astype(int)
        agree = lambda a, b: cohen_kappa_score(a, b, weights="quadratic")
        guesses = Parallel(n_jobs=4)(delayed(_guess)(seed, inputs, truth, people) for seed in range(REPEATS))
        kappa, right = np.mean([(agree(truth, guess), (truth == guess).mean()) for guess in guesses], axis=0)
        between = np.mean([agree(experts[:, a], experts[:, b]) for a, b in ((0, 1), (0, 2), (1, 2))])
        out.append((movement, len(rows), float(between), float(kappa), float(right), float(np.bincount(truth).max() / len(truth))))
    return out


def _guess(seed, inputs, truth, people):
    guess = np.empty_like(truth)
    for train, test in StratifiedGroupKFold(FOLDS, shuffle=True, random_state=seed).split(inputs, truth, people):
        model = RandomForestClassifier(300, min_samples_leaf=3, class_weight="balanced", random_state=seed)
        guess[test] = model.fit(inputs[train], truth[train]).predict(inputs[test])
    return guess


def describe(recordings, scores) -> list:
    lost = [r for r in recordings if not r.used]
    return [
        Check("Recordings where the camera lost the person for a tenth of the time or more, which are left out", len(lost), "Left out."),
        Check("Tries where the three experts didn't all give the same score", sum(len(set(three)) > 1 for three in scores.values()), "The middle score is used."),
    ]
