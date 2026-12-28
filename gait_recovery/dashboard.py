"""
Writes the dashboard's data file. Visits are given as days since the first one:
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


def write(connection, folder: Path) -> int:
    text = "window.GAIT = " + json.dumps(collect(connection), separators=(",", ":")) + ";\n"
    (folder / "data.js").write_text(text, encoding="utf-8", newline="\n")
    return len(text)
