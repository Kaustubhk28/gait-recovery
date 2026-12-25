-- A change is only clear if it's bigger than 95 in 100 of the weekly changes.
with typical as (
    select measure, percentile_cont(0.5) within group (order by change) as middle, count(*) as pairs
    from {{ ref('weekly_change') }}
    group by measure
)
select measure, t.pairs,
       percentile_cont(0.95) within group (order by abs(w.change - t.middle)) as change_limit
from {{ ref('weekly_change') }} w
join typical t using (measure)
group by measure, t.pairs
