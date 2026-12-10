select * from {{ ref('stg_trips') }} where rejection_reason is not null
