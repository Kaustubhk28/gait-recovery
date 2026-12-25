-- How much each measure moves in about a week once a patient has settled in.
-- Changes are ratios (logarithms), because people with high scores also vary more.
select person_id, measure, visit_number, change
from (
    select f.person_id, s.measure, f.visit_number, f.days_since_last,
           ln(s.value) - lag(ln(s.value)) over (partition by f.person_id, s.measure order by f.visit_number) as change
    from {{ ref('fair_visit') }} f
    join {{ source('gait', 'score') }} s using (visit_id)
) pairs
where visit_number >= 3 and days_since_last <= 8
