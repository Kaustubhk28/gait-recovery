-- Normal is the middle 90 in 100 healthy people. A change between two tries is real if it's
-- bigger than 95 in 100 of the differences you'd get by simply doing the same movement again.
select movement, measure, view, count(distinct person_id) as people,
       percentile_cont(0.05) within group (order by degrees) as low,
       percentile_cont(0.50) within group (order by degrees) as middle,
       percentile_cont(0.95) within group (order by degrees) as high,
       1.96 * sqrt(2 * avg(spread)) as real_change
from {{ ref('person_angle') }}
group by movement, measure, view
