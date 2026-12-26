# Is this patient really getting better?

A data pipeline, a dashboard and two small machine learning studies about measuring how people move. One part uses force plates and asks whether patients are really recovering. The other uses a depth camera with no markers, the Azure Kinect, and asks how close a movement is to normal. Both ask the same two things: what is normal, and is this change real?

**[Open the walking part](https://kaustubhk28.github.io/gait-recovery/dashboard/)** or **[the camera part](https://kaustubhk28.github.io/gait-recovery/dashboard/#camera)**

![The dashboard: every patient as a dot, and one patient's first and last steps against healthy people](dashboard/preview.png)

## The results in short

- **18% of patients clearly got better** (210 of 1,164), and 26 got clearly worse. For the rest, the change was too small to tell from normal week-to-week variation.
- **Walking faster can look like recovery.** 40% of the patients who look clearly better no longer do when they're compared at the same pace.
- **Better doesn't always mean normal.** 60% of patients were in the normal range at their last visit, up from 45%. But 39 of the 210 who clearly got better still weren't.
- **A normal range from one lab doesn't carry over to another.** It should flag 5% of healthy steps, and flagged 20% in a second lab.
- **On camera, where you stand changes the answer.** Two cameras filming the same squat disagreed by more than a real change for 11 of 44 people.

## Walking: what it found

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

## Movement tests on camera: what it found

![The camera part: a person doing a squat as moving body points, next to the normal range of 44 healthy people](dashboard/preview-camera.png)

45 healthy people did a deep squat, a hurdle step and a lunge in front of two Azure Kinect cameras. From the body points, the pipeline works out how far each person moved and how much their back leaned.

| Front camera | Normal range (middle 90%) | A real change is more than | People or legs where the side camera differs by more than that |
|---|---|---|---|
| Deep squat, knee bend | 99° to 142° | 15° | 11 of 44 |
| Hurdle step, hip bend | 61° to 112° | 18° | 23 of 90 |
| Lunge, front knee bend | 77° to 115° | 15° | 35 of 90 |

- **The same movement gives a different answer from a different angle.** A person should always be filmed from the same place.
- **Experts score deeper squats higher** (108°, 128° and 138° for scores 1, 2 and 3), but for the hurdle step and lunge this angle says little about the score.
- **A model can't replace the experts here.** A random forest was right for 72% of squats by people it had never seen, and always guessing the most common score is right for 70%. The experts agree with each other almost perfectly (weighted kappa 0.92, against 0.31 for the model).

## The data

All three sets are public domain (CC0).

- **[GaitRec](https://doi.org/10.6084/m9.figshare.c.4788012.v1)**, from an Austrian rehabilitation centre ([paper](https://doi.org/10.1038/s41597-020-0481-z)): 75,732 trials from 8,971 visits by 2,295 people, 211 of them healthy. The healthy people were recorded at three walking speeds, which is what makes a same-pace comparison possible.
- **[Gutenberg Gait Database](https://doi.org/10.6084/m9.figshare.c.5311538)**, from Germany ([paper](https://doi.org/10.1038/s41597-021-01014-6)): 350 healthy people, processed the same way as GaitRec on purpose. They are mostly in their twenties and all walked barefoot, so they test the normal range instead of being mixed into it.
- **[Functional movement screen dataset](https://doi.org/10.25452/figshare.plus.c.5774969)**, from Beijing ([paper](https://doi.org/10.1038/s41597-022-01188-7)): 45 healthy people filmed by two Azure Kinects and scored by three experts. Only the body points are used, never video.

## How it works

1. **Download** twelve files and check each against its published checksum.
2. **Check** the files and stop if anything is wrong: unknown codes, impossible forces, gaps, or files that don't list the same steps. Things that are allowed but could mislead, such as a change of shoes, are counted and reported.
3. **Learn a healthy step at any pace.** For each point of a step, a small regression gives the average healthy force, and how much healthy people vary, from the time the foot spends on the ground. Healthy people are always scored by a model that never saw them. The 95% band held 94% of their readings.
4. **Measure the camera recordings.** 1,350 recordings are read straight from the archive without unpacking it. Points are smoothed so one that jumps for a moment can't set the result, and 22 recordings are left out because the camera lost the person.
5. **Save** the recordings and scores to Postgres in one transaction, so a failed load keeps the last good one.
6. **Decide with dbt** ([transform/models](transform/models)). Only comparable visits count: first stay, usual shoes and insole, one a day. A change is clear if it is bigger than 95% of the changes seen between visits about a week apart. For the camera, dbt works out the normal ranges, the smallest real change and how far the two cameras disagree.
7. **Export** what the dashboard needs, only if every dbt test passed. Dates stay in the database. Weights are never read. Ages and sexes are read only for healthy walkers, to test whether they matter, and are never saved.

```mermaid
flowchart LR
  files[Force plate files, two labs] --> python[Python: check, score and test the models]
  films[Azure Kinect body points] --> python
  python --> person & visit & score & normal_limit & angle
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
    angle --> person_angle --> normal_angle --> camera_position
  end
  progress_summary & pace_effect & normal_summary & normal_angle & camera_position --> dashboard
  python --> model_result --> dashboard
```

## Run it

You need Docker, and about 2 GB of space for the recordings.

```
docker compose run --rm pipeline all
```

Then open `dashboard/index.html`. After the first download, a run takes about a minute and a half. To run only the dbt part, use `decide` instead of `all`.

There are 70 Python tests, and 24 dbt tests that also run every time the real data is processed. To run them, create a Postgres database whose name ends in `_test`:

```
pip install -r requirements.txt pytest==8.4.2
TEST_DATABASE_URL=postgresql://user:password@localhost:5432/gait_test python -m pytest
```

The camera tests need `bsdtar` (the package `libarchive-tools`; Windows already has it).

The Python tests use made-up patients and made-up bodies whose right answer is known. The most important ones check that patients who only walk faster are not called better, that when patients differ from healthy people only by being slow, the same-pace model finds nothing, and that a squat built with a 120° knee bend is measured as 120°.

## Limits

- It shows whether walking changed, not why. The recordings don't include treatment or how patients felt.
- Patients recover a little in a week, so the threshold is strict and will miss some real improvement.
- The healthy group is small and younger than the patients (median age 32, against 43). Age made almost no difference among healthy people here, but hardly any of them are over 60.
- Pace is judged by how long the foot is on the ground, because walking speed wasn't recorded for patients.
- The patients and healthy people also differ in age, and all patients come from one clinic. The models test an idea; they can't diagnose anyone.
- The camera part has 45 healthy volunteers, mostly in their twenties, and all their tries were on one day. From day to day, angles probably vary more.
- Nothing here says which camera is right, only that they disagree. That would need a motion capture lab in the same recordings.
- Microsoft stopped making the Azure Kinect in 2023, so another camera would need its own check.
- This is a personal project, not a medical device or medical advice.
