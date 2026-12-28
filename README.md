# Is this patient really getting better?

A data pipeline, a dashboard and a small machine learning study about whether patients in rehabilitation are really recovering, from how hard their feet press on a force plate.

**[Open the dashboard](https://kaustubhk28.github.io/gait-recovery/dashboard/)**

![The dashboard: every patient as a dot, and one patient's first and last steps against healthy people](dashboard/preview.png)

## The results in short

- **18% of patients clearly got better** (210 of 1,164), and 26 got clearly worse. For the rest, the change was too small to tell from normal week-to-week variation.
- **Walking faster can look like recovery.** 40% of the patients who look clearly better no longer do when they're compared at the same pace.
- **Better doesn't always mean normal.** 60% of patients were in the normal range at their last visit, up from 45%. But 39 of the 210 who clearly got better still weren't.
- **A normal range from one lab doesn't carry over to another.** It should flag 5% of healthy steps, and flagged 20% in a second lab.

## What it found

Patients in rehabilitation walk faster as the weeks go by, and [faster walking changes the forces under the foot](https://pmc.ncbi.nlm.nih.gov/articles/PMC6595586) in healthy people too. So a patient can look closer to healthy just by speeding up.

Among 1,164 patients with one injured side and at least three comparable visits:

| How the first and last visits are compared | Clearly better | No clear change | Clearly worse |
|---|---|---|---|
| Step shape against healthy people, ignoring pace | 24.7% | 73.6% | 1.7% |
| Step shape against healthy people **at the same pace** | 18.0% | 79.7% | 2.2% |
| Difference between left and right leg | 12.0% | 83.2% | 4.8% |
| Walking pace itself (better means faster) | 28.4% | 70.4% | 1.1% |

**Of the 287 patients who look clearly better when pace is ignored, 115 (40%) no longer do at the same pace.** Three other ways of setting the threshold gave 39% to 41%.

## Better is not the same as normal

A visit counts as normal if the step is as close to the healthy average as 95 in 100 healthy steps are, at the same pace. By that rule, 45% of patients were in the normal range at their first visit and 60% at their last. Of the 210 who are clearly better, 171 are now in it and 39 aren't there yet. Heel injuries end furthest away, with 34% in the range.

Two checks on how far that range can be trusted:

- **Does it matter that the healthy people are younger than the patients?** Hardly. Knowing the pace cuts the error of a predicted healthy step from 8.9% to 5.9% of body weight. Adding shoes and sex brings it to 5.6%, and adding age changes nothing further. Few of the healthy people are over 60, though.
- **Does it work in another lab?** Not well. I tried it on 350 healthy people from a second lab in Germany, processed the same way. It is built to flag 5% of healthy steps and flags 2% of the first lab's barefoot walkers, but 20% of the second lab's. So a normal range needs checking before it's used somewhere new.

A fixed limit would have been wrong too. Healthy people differ more when they walk unusually fast or slowly, so the limit follows the pace (quantile regression, in [normal.py](gait_recovery/normal.py)).

## Machine learning makes the same mistake

I trained a model to tell the 2,084 injured patients from healthy people, and tested it on people it had never seen. It ranked a patient above a healthy person 97% of the time, which looks excellent. Then I gave it **the same healthy people walking slowly**, and it called 68% of them injured. It had partly learned "slow" instead of "injured".

| Model | Patients found | Healthy slow walkers called injured |
|---|---|---|
| Ignoring pace | 93% | **68%** (95% range 62 to 74) |
| Also trained on slow and fast walkers | 90% | 34% |
| Steps compared at the same pace | 91% | 25% |
| Both | 91% | **22%** (95% range 16 to 27) |

Every model is set to flag 1 in 10 healthy people at their own pace. Matching pace has a cost: false alarms among fast walkers go from 1% to 16%.

It is a deliberately simple model (logistic regression), scored with five-fold cross-validation repeated five times. People are never split between training and testing, and the healthy step is learned again inside every fold. The code is in [classifier.py](gait_recovery/classifier.py).

**What didn't work:** I also tried to predict from the first visit who would clearly improve. How far a patient starts from healthy predicts that almost as well by itself (AUC 0.75) as a model given everything (0.76), so I left it out.

## The data

Both sets are public domain (CC0).

- **[GaitRec](https://doi.org/10.6084/m9.figshare.c.4788012.v1)**, from an Austrian rehabilitation centre ([paper](https://doi.org/10.1038/s41597-020-0481-z)): 75,732 trials from 8,971 visits by 2,295 people, 211 of them healthy. The healthy people were recorded at three walking speeds, which is what makes a same-pace comparison possible.
- **[Gutenberg Gait Database](https://doi.org/10.6084/m9.figshare.c.5311538)**, from Germany ([paper](https://doi.org/10.1038/s41597-021-01014-6)): 350 healthy people, processed the same way as GaitRec on purpose. They are mostly in their twenties and all walked barefoot, so they test the normal range instead of being mixed into it.

## How it works

1. **Download** ten files and check each against its published checksum.
2. **Check** the files and stop if anything is wrong: unknown codes, impossible forces, gaps, or files that don't list the same steps. Things that are allowed but could mislead, such as a change of shoes, are counted and reported.
3. **Learn a healthy step at any pace.** For each point of a step, a small regression gives the average healthy force, and how much healthy people vary, from the time the foot spends on the ground. Healthy people are always scored by a model that never saw them. The 95% band held 94% of their readings.
4. **Save** the recordings and scores to Postgres in one transaction, so a failed load keeps the last good one.
5. **Decide with dbt** ([transform/models](transform/models)). Only comparable visits count: first stay, usual shoes and insole, one a day. A change is clear if it is bigger than 95% of the changes seen between visits about a week apart.
6. **Export** what the dashboard needs, only if every dbt test passed. Dates stay in the database. Weights are never read. Ages and sexes are read only for healthy walkers, to test whether they matter, and are never saved.

```mermaid
flowchart LR
  files[Force plate files, two labs] --> python[Python: check, score and test the models]
  python --> person & visit & score & normal_limit
  subgraph dbt
    visit --> fair_visit
    person --> fair_visit
    fair_visit --> weekly_change --> change_limit --> progress
    score --> weekly_change
    score --> progress
    fair_visit --> progress
    progress --> progress_summary & pace_effect
    fair_visit --> normal_progress --> normal_summary
    normal_limit --> normal_progress
  end
  progress_summary & pace_effect & normal_summary --> dashboard
  python --> model_result --> dashboard
```

## Run it

You need Docker, and about 1 GB of space for the recordings.

```
docker compose run --rm pipeline all
```

Then open `dashboard/index.html`. After the first download, a run takes about a minute and a half. To run only the dbt part, use `decide` instead of `all`.

There are 54 Python tests, and 20 dbt tests that also run every time the real data is processed. To run them, create a Postgres database whose name ends in `_test`:

```
pip install -r requirements.txt pytest==8.4.2
TEST_DATABASE_URL=postgresql://user:password@localhost:5432/gait_test python -m pytest
```

The Python tests use made-up patients whose right answer is known. The most important ones check that patients who only walk faster are not called better, and that when patients differ from healthy people only by being slow, the same-pace model finds nothing.

## Limits

- It uses only how hard the foot pushes straight down. A full walking analysis also needs the push forward, backward and sideways.
- It shows whether walking changed, not why. The recordings don't include treatment or how patients felt.
- Patients recover a little in a week, so the threshold is strict and will miss some real improvement.
- The healthy group is small and younger than the patients (median age 32, against 43). Age made almost no difference among healthy people here, but hardly any of them are over 60.
- Pace is judged by how long the foot is on the ground, because walking speed wasn't recorded for patients.
- The patients and healthy people also differ in age, and all patients come from one clinic. The models test an idea; they can't diagnose anyone.
- This is a personal project, not a medical device or medical advice.
