"""
A small set of made-up recordings in GaitRec's exact file format, where the right
answer is known: some patients only speed up, some walk differently, some don't
change. The real files are too big for tests and nobody knows their right answer.
"""
import io
import json
import tarfile

import numpy as np
import pandas as pd

POINTS = np.linspace(0, 1, 101)
FASTER, BETTER, STEADY, WORSE = "only faster", "better pattern", "no change", "worse pattern"


def step(ms, limp=0.0):
    """Two peaks and a dip. Faster steps have higher peaks and a deeper dip. A limp flattens them."""
    lift = (760 - ms) / 1000 - 0.15 * limp
    peak = lambda centre, width: np.exp(-(((POINTS - centre) / width) ** 2))
    edges = np.clip(np.minimum(POINTS, 1 - POINTS) / 0.12, 0, 1)
    return edges * (0.85 + (0.25 + lift) * (peak(0.25, 0.12) + peak(0.77, 0.12)) - (0.05 + lift) * peak(0.5, 0.13))


class Clinic:
    def __init__(self, seed=7):
        self.random = np.random.default_rng(seed)
        self.people, self.visits = 0, 0
        self.metadata, self.steps = [], []

    def person(self):
        self.people += 1
        return self.people, self.random.normal(0, 0.02), self.random.normal(0, 12)

    def visit(self, person, day, ms, limp=0.0, injury="HC", side=np.nan, pace=2, **other):
        number, level, slower = person
        self.visits += 1
        self.metadata.append({
            "SUBJECT_ID": number, "SESSION_ID": self.visits, "CLASS_LABEL": injury, "CLASS_LABEL_DETAILED": injury,
            "SEX": number % 2, "AGE": 40, "HEIGHT": np.nan, "BODY_WEIGHT": 736.0, "BODY_MASS": 75.0, "SHOE_SIZE": np.nan,
            "AFFECTED_SIDE": side, "SHOD_CONDITION": 1, "ORTHOPEDIC_INSOLE": 0, "SPEED": pace, "READMISSION": 0,
            "SESSION_TYPE": 1, "SESSION_DATE": (pd.Timestamp("2015-01-05") + pd.Timedelta(days=day)).strftime("%d.%m.%Y"),
            "TRAIN": 0, "TRAIN_BALANCED": 0, "TEST": 0, **other})
        ms = ms + slower + self.random.normal(0, 4)
        for trial in range(1, 6):
            both = {}
            for name, code in (("left", 0), ("right", 1)):
                took = int(round((ms + self.random.normal(0, 8)) / 4)) * 4
                curve = step(took, limp if code == side else limp * 0.2) + level + self.random.normal(0, 0.012, 101)
                both[name] = took, curve
            self.steps.append((number, self.visits, trial, both))
        return self.visits

    def write(self, folder, extra=None):
        folder.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(self.metadata).assign(**extra or {}).to_csv(folder / "GRF_metadata.csv", index=False)
        for side in ("left", "right"):
            head = ["SUBJECT_ID", "SESSION_ID", "TRIAL_ID"]
            scaled = pd.DataFrame([[*key, *both[side][1].round(5)] for *key, both in self.steps],
                                  columns=head + [f"F_V_PRO_{i}" for i in range(1, 102)])
            longest = max(both[side][0] for *_, both in self.steps) // 4
            original = pd.DataFrame([[*key, *([500.0] * (both[side][0] // 4)), *([np.nan] * (longest - both[side][0] // 4))]
                                     for *key, both in self.steps],
                                    columns=head + [f"F_V_RAW_{i}" for i in range(1, longest + 1)])
            scaled.assign(**extra or {}).to_csv(folder / f"GRF_F_V_PRO_{side}.csv", index=False)
            original.assign(**extra or {}).to_csv(folder / f"GRF_F_V_RAW_{side}.csv", index=False)


def second_lab(folder, odd=0.0, people=40):
    """Healthy people from somewhere else, each with two visits. If `odd` isn't 0, their steps are shaped differently."""
    made = Clinic(seed=11)
    for _ in range(people):
        person = made.person()
        for day in (0, 1):
            made.visit(person, day, 700, limp=odd, side=np.nan)
    made.steps = [(n, v, t, {leg: (took, curve + odd * 0.2 * np.sin(POINTS * np.pi)) for leg, (took, curve) in both.items()}) for n, v, t, both in made.steps]
    made.write(folder, extra={"DATASET_ID": 1})


# first and last contact time (ms), first and last limp
STORIES = {FASTER: (860, 660, 0.35, 0.35), BETTER: (740, 740, 1.0, 0.1), STEADY: (740, 740, 0.5, 0.5), WORSE: (740, 740, 0.1, 1.0)}


def clinic():
    """30 healthy people at three paces and 60 patients with six weekly visits each."""
    made = Clinic()
    for _ in range(30):
        person = made.person()
        for pace, ms in ((1, 850), (2, 700), (3, 590)):
            made.visit(person, 0, ms, pace=pace)
    story_of = {}
    for index in range(60):
        story = (FASTER, BETTER, STEADY, STEADY, STEADY, WORSE)[index % 6]
        person, side = made.person(), index % 2
        story_of[person[0]] = story
        ms_first, ms_last, limp_first, limp_last = STORIES[story]
        for week, done in enumerate((0, 1, 1, 1, 1, 1)):
            made.visit(person, 7 * week, ms_first + (ms_last - ms_first) * done, max(0, limp_first + (limp_last - limp_first) * done
                       + made.random.normal(0, 0.04)), injury="HKAC"[index % 4], side=side)
    return made, story_of


# ---- movement tests on camera: bodies whose angles are known exactly
def body(knees=(0, 0), hips=(0, 0), lean=0.0):
    """32 points in millimetres, like the Azure Kinect gives: x to the right, y down, z away from the camera."""
    turn = lambda degrees: (np.cos(np.radians(degrees)), np.sin(np.radians(degrees)))
    points = np.zeros((32, 3))
    for leg, x, knee, hip in ((LEFT_LEG, 120, *[pair[0] for pair in (knees, hips)]), (RIGHT_LEG, -120, *[pair[1] for pair in (knees, hips)])):
        down, back = turn(knee)
        points[leg[2]] = x, 0, 3000
        points[leg[1]] = x, -400, 3000
        points[leg[0]] = x, -400 - 400 * down, 3000 + 400 * back
        if hip:                                                          # this leg is lifted in front instead
            down, forward = turn(hip)
            points[leg[0]] = x, -800, 3000
            points[leg[1]] = x, -800 + 400 * down, 3000 - 400 * forward
            points[leg[2]] = points[leg[1]] + [0, 400, 0]
        points[leg[2] + 1] = points[leg[2]] + [0, 40, -120]
    points[0] = (points[LEFT_LEG[0]] + points[RIGHT_LEG[0]]) / 2
    up, forward = turn(lean)
    points[3] = points[0] + [0, -500 * up, -500 * forward]
    for shoulder, x in ((5, 180), (12, -180)):
        points[shoulder] = points[3] + [x, 20, 0]
        points[shoulder + 1] = points[shoulder] + [0, -250, 0]
        points[shoulder + 2] = points[shoulder] + [0, -500, 0]
    points[26] = points[3] + [0, -200, 0]
    return points


LEFT_LEG, RIGHT_LEG = (18, 19, 20), (22, 23, 24)


def film(peak, frames=40, missing=0):
    """One recording: from standing to the deepest point and back. `peak` says what the body does at the deepest point."""
    out = []
    for i in range(frames):
        part = np.sin(np.pi * i / (frames - 1))
        pose = {name: tuple(v * part for v in value) if isinstance(value, tuple) else value * part for name, value in peak.items()}
        out.append({"bodies": [] if i < missing else [{"body_id": 1, "joint_positions": body(**pose).round(2).tolist()}]})
    return json.dumps({"frames": out}).encode()


def write_films(folder, people=24, seed=3):
    """Every person, every test, two tries, two cameras. The side camera always sees 10 degrees less. Returns each person's true squat."""
    random, squat = np.random.default_rng(seed), {}
    folder.mkdir(parents=True, exist_ok=True)
    scores = {}
    with tarfile.open(folder / "skeletons.rar", "w") as archive:          # bsdtar looks inside, not at the name
        for person in range(1, people + 1):
            squat[person] = 80 + 60 * person / people
            scores[f"s{person:02}"] = {test: {f"e{e}": [1 + person % 3] * 3 for e in (1, 2)} for test in ("m01", "m02", "m03", "m04", "m05", "m06")}
            for test in ("m01", "m02", "m03", "m04", "m05", "m06"):
                for repeat, shift in ((1, -2.0), (2, 2.0)):
                    for view, seen in (("front", 0), ("side", -10)):
                        reach = squat[person] + shift + seen
                        peak = {"m03": {"hips": (reach, 0)}, "m04": {"hips": (0, reach)}, "m05": {"knees": (reach, 60)}, "m06": {"knees": (60, reach)}}.get(test, {"knees": (reach, reach)})
                        lost = 20 if (person, test, repeat, view) == (1, "m01", 1, "side") else 0
                        content = film({**peak, "lean": float(random.uniform(5, 25))}, missing=lost)
                        entry = tarfile.TarInfo(f"Skeleton data/{view.title()}/{view}_s{person:02}_{test}_20210522141451_e{repeat}.json")
                        entry.size = len(content)
                        archive.addfile(entry, io.BytesIO(content))
    (folder / "expert_scores.json").write_text(json.dumps(scores))
    return squat
