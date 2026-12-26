{{ config(materialized='view') }}
-- The range is built so that 5 in 100 healthy steps fall outside. Does that hold for people it never saw?
with grouped as (
    select 1 as position, 'Same lab, all shoes and paces' as walkers, * from {{ source('gait', 'healthy_check') }} where lab = 'first'
    union all
    select 2, 'Same lab, barefoot at own pace', * from {{ source('gait', 'healthy_check') }} where lab = 'first' and barefoot and own_pace
    union all
    select 3, 'Second lab, barefoot at own pace', * from {{ source('gait', 'healthy_check') }} where lab = 'second' and barefoot and own_pace
)
select position, walkers, count(distinct person_id) as people, count(*) as legs, avg(outside::int)::double precision as outside
from grouped
group by position, walkers
