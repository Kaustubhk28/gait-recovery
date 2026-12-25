{{ config(indexes=[{'columns': ['person_id', 'measure'], 'unique': true}]) }}
-- First visit against last visit, for patients with at least three.
with ends as (
    select f.person_id, s.measure, max(f.visits) as visits, max(f.day) as days,
           max(s.value) filter (where f.visit_number = 1)        as first_value,
           max(s.value) filter (where f.visit_number = f.visits) as last_value
    from {{ ref('fair_visit') }} f
    join {{ source('gait', 'score') }} s using (visit_id)
    where f.visits >= 3
    group by f.person_id, s.measure
)
select p.person_id, p.injury, e.measure, e.visits, e.days, e.first_value, e.last_value,
       case
           when ln(e.first_value) - ln(e.last_value) >  c.change_limit then 'better'
           when ln(e.first_value) - ln(e.last_value) < -c.change_limit then 'worse'
           else 'no clear change'
       end as verdict
from ends e
join {{ source('gait', 'person') }} p using (person_id)
join {{ ref('change_limit') }} c using (measure)
