{{ config(materialized='view') }}
select coalesce(injury, 'all') as injury, measure, count(*) as patients,
       count(*) filter (where verdict = 'better')          as better,
       count(*) filter (where verdict = 'no clear change') as no_clear_change,
       count(*) filter (where verdict = 'worse')           as worse
from {{ ref('progress') }}
group by grouping sets ((injury, measure), (measure))
