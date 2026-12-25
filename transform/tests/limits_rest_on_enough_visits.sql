-- With fewer pairs than this, one unusual patient could move the limit.
select * from {{ ref('change_limit') }} where pairs < 200 or change_limit <= 0
