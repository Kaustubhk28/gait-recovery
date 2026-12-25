{{ config(materialized='view') }}
-- Patients who look better when pace is ignored, and how many still do at the same pace.
select count(*) filter (where ignoring.verdict = 'better')                                 as better_ignoring_pace,
       count(*) filter (where ignoring.verdict = 'better' and same.verdict = 'better')     as still_better_at_same_pace,
       count(*) filter (where ignoring.verdict = 'better' and same.verdict <> 'better')    as not_better_at_same_pace,
       count(*) filter (where ignoring.verdict = 'better' and same.verdict <> 'better' and pace.verdict = 'better')
                                                                                            as of_those_clearly_faster
from {{ ref('progress') }} ignoring
join {{ ref('progress') }} same on same.person_id = ignoring.person_id and same.measure = 'pattern'
join {{ ref('progress') }} pace on pace.person_id = ignoring.person_id and pace.measure = 'contact_ms'
where ignoring.measure = 'pattern_any_pace'
