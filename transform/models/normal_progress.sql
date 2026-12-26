{{ config(indexes=[{'columns': ['person_id'], 'unique': true}]) }}
-- Better is not the same as normal: was the patient inside the range that 95 in 100
-- healthy steps stay in at the same pace, at the first visit and at the last?
select p.person_id, p.injury,
       bool_or(s.value <= n.value) filter (where f.visit_number = 1)        as first_normal,
       bool_or(s.value <= n.value) filter (where f.visit_number = f.visits) as last_normal
from {{ ref('fair_visit') }} f
join {{ source('gait', 'person') }} p using (person_id)
join {{ source('gait', 'score') }} s on s.visit_id = f.visit_id and s.measure = 'pattern'
join {{ source('gait', 'normal_limit') }} n on n.visit_id = f.visit_id
where f.visits >= 3
group by p.person_id, p.injury
