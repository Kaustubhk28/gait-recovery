"""
Writes the dashboard's two data files, one for each part of the page. Visits are given as days since the first one:
the page doesn't need real dates, so they never leave the database.
"""
import json
from pathlib import Path

MEASURES = ("contact_ms", "left_right", "pattern_any_pace", "pattern")
EVERY = 2                        # every second point of the step is plenty for a chart

PATIENTS = """
select f.person_id, p.injury, p.injured_side,
       array_agg(f.day order by f.visit_number) as days,
       array_agg((select array_agg(s.value order by array_position(%(measures)s::text[], s.measure))
                  from gait.score s where s.visit_id = f.visit_id) order by f.visit_number) as scores,
       (select array_agg(g.verdict order by array_position(%(measures)s::text[], g.measure))
        from gait_results.progress g where g.person_id = f.person_id) as verdicts,
       (select array[n.first_normal, n.last_normal] from gait_results.normal_progress n where n.person_id = f.person_id) as normal,
       (array_agg(f.visit_id order by f.visit_number))[1]            as first_visit,
       (array_agg(f.visit_id order by f.visit_number desc))[1]       as last_visit,
       bool_or(v.shoes = 'barefoot')                                 as barefoot
from gait_results.fair_visit f
join gait.person p using (person_id)
join gait.visit v using (visit_id)
where f.visits >= 3
group by f.person_id, p.injury, p.injured_side
order by f.person_id
"""


def collect(connection) -> dict:
    ask = lambda sql, values=None: connection.execute(sql, values).fetchall()
    curves = {(visit, leg): [round(x * 1000) for x in force[::EVERY]] for visit, leg, force in ask("""
        select c.visit_id, c.leg, c.force from gait.curve c join gait_results.fair_visit f using (visit_id)
        where f.visits >= 3 and f.visit_number in (1, f.visits)""")}
    patients = []
    for person, injury, side, days, scores, verdicts, normal, first, last, barefoot in ask(PATIENTS, {"measures": list(MEASURES)}):
        other = "right" if side == "left" else "left"
        patients.append({
            "id": person, "injury": injury, "side": side, "barefoot": barefoot, "days": days,
            "scores": [[round(v[0]), *(round(x, 2) for x in v[1:])] for v in scores],
            "verdicts": [v[0] for v in verdicts],                       # b, n or w
            "normal": [int(n) for n in normal],                         # inside the normal range at the first visit, and at the last
            "first": [curves[first, side], curves[first, other]],
            "last": [curves[last, side], curves[last, other]],
        })
    return {
        "measures": MEASURES,
        "paceLimits": ask("select fastest_ms, slowest_ms from gait.load_run order by run_id desc limit 1")[0],
        "healthyPeople": ask("select count(*) from gait.person where injury = 'healthy'")[0][0],
        "healthyStep": [[round(x, 5) for x in row] for row in ask("""
            select base, pace, pace_squared, barefoot, spread_base, spread_pace, usual_average, usual_spread
            from gait.healthy_step where point %% %(every)s = 0 order by point""", {"every": EVERY})],
        "changeLimit": {m: [limit, pairs] for m, limit, pairs in ask("select measure, change_limit, pairs from gait_results.change_limit")},
        "summary": [list(row) for row in ask("select * from gait_results.progress_summary order by injury, measure")],
        "checks": [list(row) for row in ask("select name, found, action from gait.data_check order by position")],
        "models": [[row[0], *row[1:3], *(round(x, 3) for x in row[3:])] for row in ask("""
            select model, patients, healthy, auc, found, alarm_slow, alarm_own, alarm_fast, slow_low, slow_high
            from gait.model_result order by position""")],
        "normal": ask("select * from gait_results.normal_summary order by injury"),
        "healthyCheck": [[*row[:3], round(row[3], 3)] for row in ask("select walkers, people, legs, outside from gait_results.normal_check order by position")],
        "whatMatters": [[known, round(miss, 2)] for known, miss in ask("select known, miss from gait.what_matters order by position")],
        "patients": patients,
    }


def collect_camera(connection) -> dict:
    """For every person and test, the repeat closest to their average is the one the page draws."""
    ask = lambda sql, values=None: connection.execute(sql, values).fetchall()
    tenths = lambda degrees: [None if x is None else round(x, 1) for x in degrees]          # front camera, side camera
    people = [{"id": person, "movement": movement, "leg": leg, "reach": tenths(reach), "lean": tenths(lean), "motion": motion}
              for person, movement, leg, reach, lean, motion in ask("""
        with side as (select * from gait_results.person_angle where view = 'side')
        select distinct on (a.movement, a.person_id, a.leg) a.person_id, a.movement, a.leg,
               array[a.degrees, s.degrees], array[l.degrees, t.degrees], m.points
        from gait_results.person_angle a
        join gait_results.person_angle l on (l.person_id, l.movement, l.leg, l.view, l.measure) = (a.person_id, a.movement, a.leg, 'front', 'lean')
        left join side s on (s.person_id, s.movement, s.leg, s.measure) = (a.person_id, a.movement, a.leg, 'reach')
        left join side t on (t.person_id, t.movement, t.leg, t.measure) = (a.person_id, a.movement, a.leg, 'lean')
        join camera.recording r on (r.person_id, r.movement, r.leg, r.view) = (a.person_id, a.movement, a.leg, 'front') and r.used
        join camera.angle g on g.recording_id = r.recording_id and g.measure = 'reach'
        join camera.motion m on m.recording_id = r.recording_id
        where a.view = 'front' and a.measure = 'reach'
        order by a.movement, a.person_id, a.leg, abs(g.degrees - a.degrees), r.repeat""")]
    return {
        "range": [[*row[:3], *(round(x, 1) for x in row[3:])] for row in ask("""
            select movement, measure, people, low, middle, high, real_change from gait_results.normal_angle where view = 'front' order by movement, measure""")],
        "views": [[*row[:4], *(round(x, 1) for x in row[4:])] for row in ask("""
            select movement, measure, pairs, too_far, typical_gap, average_gap from gait_results.camera_position order by movement, measure""")],
        "experts": [[movement, score, [round(x, 1) for x in degrees]] for movement, score, degrees in ask("""
            select r.movement, r.expert_score, array_agg(a.degrees order by a.degrees) from camera.recording r join camera.angle a using (recording_id)
            where r.view = 'front' and a.measure = 'reach' group by r.movement, r.expert_score order by 1, 2""")],
        "model": [[*row[:2], *(round(x, 2) for x in row[2:])] for row in ask("""
            select movement, recordings, experts_agree, model_agrees, model_right, most_common from camera.expert_model order by movement""")],
        "checks": [list(row) for row in ask("select name, found from camera.data_check order by position")],
        "people": people,
    }


def write(connection, folder: Path) -> list:
    written = []
    for name, variable, data in (("data.js", "GAIT", collect(connection)), ("camera-data.js", "CAMERA", collect_camera(connection))):
        text = f"window.{variable} = " + json.dumps(data, separators=(",", ":")) + ";\n"
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
        written.append((name, len(text)))
    return written
