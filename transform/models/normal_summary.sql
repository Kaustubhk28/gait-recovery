{{ config(materialized='view') }}
select coalesce(n.injury, 'all') as injury, count(*) as patients,
       count(*) filter (where n.first_normal)                            as first_normal,
       count(*) filter (where n.last_normal)                             as last_normal,
       count(*) filter (where g.verdict = 'better')                      as better,
       count(*) filter (where g.verdict = 'better' and n.last_normal)    as better_and_normal
from {{ ref('normal_progress') }} n
join {{ ref('progress') }} g on g.person_id = n.person_id and g.measure = 'pattern'
group by grouping sets ((n.injury), ())
