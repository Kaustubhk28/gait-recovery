-- A range from a handful of people, or one that isn't in order, shouldn't reach the page.
select movement, measure, view from {{ ref('normal_angle') }}
where people < 20 or not (low < middle and middle < high) or real_change <= 0
