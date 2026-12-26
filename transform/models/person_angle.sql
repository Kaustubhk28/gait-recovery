-- Each person's average over their repeats, and how much the repeats differ.
select r.person_id, r.movement, r.leg, r.view, a.measure,
       avg(a.degrees) as degrees, count(*) as repeats, var_samp(a.degrees) as spread
from {{ source('camera', 'recording') }} r
join {{ source('camera', 'angle') }} a using (recording_id)
where r.used
group by r.person_id, r.movement, r.leg, r.view, a.measure
