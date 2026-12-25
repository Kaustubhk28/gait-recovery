-- Without this, a missing score would quietly become "no clear change".
select f.visit_id, count(s.measure) as scores
from {{ ref('fair_visit') }} f
left join {{ source('gait', 'score') }} s using (visit_id)
group by f.visit_id
having count(s.measure) <> 4
