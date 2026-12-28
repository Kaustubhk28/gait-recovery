"""
A small set of made-up recordings in GaitRec's exact file format, where the right
answer is known: some patients only speed up, some walk differently, some don't
change. The real files are too big for tests and nobody knows their right answer.
"""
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
