-- The same movement, filmed at the same time from the front and from the side.
select f.movement, f.measure, count(*) as pairs,
       count(*) filter (where abs(f.degrees - s.degrees) > n.real_change)      as too_far,
       percentile_cont(0.5) within group (order by abs(f.degrees - s.degrees)) as typical_gap,
       avg(f.degrees - s.degrees)                                              as average_gap
from {{ ref('person_angle') }} f
join {{ ref('person_angle') }} s using (person_id, movement, leg, measure)
join {{ ref('normal_angle') }} n on n.movement = f.movement and n.measure = f.measure and n.view = 'front'
where f.view = 'front' and s.view = 'side'
group by f.movement, f.measure
