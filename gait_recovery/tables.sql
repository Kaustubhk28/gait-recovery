-- One row per person, per visit, per leg and per measure.
create schema if not exists gait;

create table if not exists gait.person (
    person_id      integer primary key,
    injury         text not null check (injury in ('healthy', 'hip', 'knee', 'ankle', 'heel')),
    -- null when healthy, or when the recorded side changes between visits
    injured_side   text check (injured_side in ('left', 'right', 'both'))
);

create table if not exists gait.visit (
    visit_id       integer primary key,
    person_id      integer not null references gait.person,
    visit_date     date not null,
    shoes          text not null check (shoes in ('barefoot', 'normal', 'orthopedic')),
    insole         text not null check (insole in ('yes', 'no', 'unknown')),
    pace           text not null check (pace in ('slow', 'own pace', 'fast')),
    readmission    smallint not null check (readmission >= 0),
    steps          smallint not null check (steps >= 3),
    left_ms        real not null check (left_ms between 200 and 3000),
    right_ms       real not null check (right_ms between 200 and 3000)
);
create index if not exists visit_by_person on gait.visit (person_id, visit_date);

-- The average step of each leg: 101 points, in multiples of body weight.
create table if not exists gait.curve (
    visit_id  integer not null references gait.visit,
    leg       text not null check (leg in ('left', 'right')),
    force     real[] not null check (cardinality(force) = 101),
    primary key (visit_id, leg)
);

-- In every measure, lower is better.
create table if not exists gait.score (
    visit_id  integer not null references gait.visit,
    measure   text not null check (measure in ('contact_ms', 'left_right', 'pattern_any_pace', 'pattern')),
    value     double precision not null check (value > 0),
    primary key (visit_id, measure)
);

-- What a healthy step looks like at any pace: see gait_recovery/healthy.py.
create table if not exists gait.healthy_step (
    point         smallint primary key check (point between 0 and 100),
    base          double precision not null,
    pace          double precision not null,
    pace_squared  double precision not null,
    barefoot      double precision not null,
    spread_base   double precision not null,
    spread_pace   double precision not null,
    -- the simpler comparison: healthy people at their own pace, whatever the patient's pace
    usual_average double precision not null,
    usual_spread  double precision not null
);

create table if not exists gait.data_check (
    position  smallint primary key,
    name      text not null,
    found     integer not null,
    action    text not null
);

create table if not exists gait.load_run (
    run_id       integer generated always as identity primary key,
    finished_at  timestamptz not null default now(),
    fastest_ms   double precision not null,
    slowest_ms   double precision not null
);

-- Models that tell patients from healthy people, tested on people they never saw.
create table if not exists gait.model_result (
    position    smallint primary key,
    model       text not null unique,
    patients    integer not null,
    healthy     integer not null,
    auc         double precision not null check (auc between 0 and 1),
    found       double precision not null check (found between 0 and 1),
    alarm_own   double precision not null check (alarm_own between 0 and 1),
    alarm_slow  double precision not null check (alarm_slow between 0 and 1),
    alarm_fast  double precision not null check (alarm_fast between 0 and 1),
    slow_low    double precision not null,
    slow_high   double precision not null
);

-- How far from healthy a visit can be and still count as normal at that pace: see gait_recovery/normal.py.
create table if not exists gait.normal_limit (
    visit_id  integer primary key references gait.visit,
    value     double precision not null check (value > 0)
);

-- Healthy people from both labs, tried against the normal range. Visit numbers start again in the second lab.
create table if not exists gait.healthy_check (
    lab        text not null check (lab in ('first', 'second')),
    visit_id   integer not null,
    person_id  integer not null,
    leg        text not null check (leg in ('left', 'right')),
    barefoot   boolean not null,
    own_pace   boolean not null,
    outside    boolean not null,
    primary key (lab, visit_id, leg)
);

-- How far off a predicted healthy step is, knowing one more thing about the person each time.
create table if not exists gait.what_matters (
    position  smallint primary key,
    known     text not null unique,
    miss      double precision not null check (miss > 0)      -- % of body weight
);

-- Movement tests filmed by a depth camera: see gait_recovery/camera.py.
create schema if not exists camera;

create table if not exists camera.recording (
    recording_id  integer primary key,
    person_id     smallint not null,
    movement      text not null check (movement in ('squat', 'hurdle step', 'lunge')),
    leg           text not null check (leg in ('left', 'right', 'both')),
    repeat        smallint not null,
    view          text not null check (view in ('front', 'side')),
    frames        integer not null,
    seen          real not null check (seen between 0 and 1),
    used          boolean not null,
    expert_score  smallint not null check (expert_score between 0 and 3),
    unique (person_id, movement, leg, repeat, view)
);

create table if not exists camera.angle (
    recording_id  integer not null references camera.recording,
    measure       text not null check (measure in ('reach', 'lean')),
    degrees       double precision not null check (degrees between 0 and 180),
    primary key (recording_id, measure)
);

-- The body in motion, for the dashboard to draw: moments x 17 points x 3, in units of 5 mm.
create table if not exists camera.motion (
    recording_id  integer primary key references camera.recording,
    points        smallint[] not null
);

create table if not exists camera.data_check (like gait.data_check including all);

create table if not exists camera.expert_model (
    movement        text primary key,
    recordings      integer not null,
    experts_agree   double precision not null,
    model_agrees    double precision not null,
    model_right     double precision not null check (model_right between 0 and 1),
    most_common     double precision not null check (most_common between 0 and 1)
);
