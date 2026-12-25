{{ config(indexes=[{'columns': ['visit_id'], 'unique': true}, {'columns': ['person_id']}]) }}
-- Visits that can fairly be compared: one injured side, the patient's first stay,
-- their usual shoes and insole, and one visit a day.
with usual as (
    select person_id, mode() within group (order by shoes || '/' || insole) as setup
    from {{ source('gait', 'visit') }}
    where readmission = 0
    group by person_id
), one_a_day as (
    select distinct on (v.person_id, v.visit_date) v.person_id, v.visit_id, v.visit_date
    from {{ source('gait', 'visit') }} v
    join {{ source('gait', 'person') }} p using (person_id)
    join usual u using (person_id)
    where p.injured_side in ('left', 'right')
      and p.injury <> 'healthy'
      and v.readmission = 0
      and v.shoes || '/' || v.insole = u.setup
    order by v.person_id, v.visit_date, v.visit_id
)
select person_id, visit_id, visit_date,
       row_number() over visits                             as visit_number,
       count(*) over (partition by person_id)               as visits,
       visit_date - first_value(visit_date) over visits     as day,
       visit_date - lag(visit_date) over visits             as days_since_last
from one_a_day
window visits as (partition by person_id order by visit_date)
