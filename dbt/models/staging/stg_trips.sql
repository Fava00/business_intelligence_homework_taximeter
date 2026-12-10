with typed as (
  select
    source as service_id,
    partition_key as source_partition,
    source_row,
    md5(source || ':' || partition_key || ':' || source_row::text) as trip_id,
    (payload ->> case when source = 'yellow' then 'tpep_pickup_datetime' else 'lpep_pickup_datetime' end)::timestamp as pickup_local,
    (payload ->> case when source = 'yellow' then 'tpep_dropoff_datetime' else 'lpep_dropoff_datetime' end)::timestamp as dropoff_local,
    (payload ->> 'PULocationID')::integer as pickup_zone_id,
    (payload ->> 'DOLocationID')::integer as dropoff_zone_id,
    (payload ->> 'passenger_count')::integer as passenger_count,
    (payload ->> 'trip_distance')::numeric as trip_distance,
    (payload ->> 'fare_amount')::numeric as fare_amount,
    (payload ->> 'total_amount')::numeric as total_amount
  from {{ source('raw', 'source_records') }}
  where source in ('yellow', 'green')
), with_runs as (
  select typed.*, runs.run_id, zones.zone_run_id
  from typed
  join (
    select source, partition_key, max(id) as run_id
    from {{ source('raw', 'ingestion_runs') }}
    where status = 'success' and source in ('yellow', 'green')
    group by source, partition_key
  ) runs on typed.service_id = runs.source and typed.source_partition = runs.partition_key
  cross join (
    select max(id) as zone_run_id from {{ source('raw', 'ingestion_runs') }}
    where status = 'success' and source = 'zones'
  ) zones
), validated as (
  select t.*,
    case
      when pickup_local is null or dropoff_local is null then 'missing_timestamp'
      when pickup_local < timestamp '2025-01-01' or pickup_local >= timestamp '2025-07-01' then 'pickup_outside_period'
      when not {{ local_time_valid('pickup_local') }} or not {{ local_time_valid('dropoff_local') }} then 'ambiguous_or_nonexistent_local_time'
      when dropoff_local <= pickup_local then 'nonpositive_local_duration'
      when (dropoff_local at time zone 'America/New_York') - (pickup_local at time zone 'America/New_York') > interval '24 hours' then 'duration_over_24_hours'
      when pickup_zone.zone_id is null then 'invalid_pickup_zone'
      when dropoff_zone.zone_id is null then 'invalid_dropoff_zone'
      when fare_amount is null or fare_amount::text in ('NaN', 'Infinity', '-Infinity') or fare_amount < 0 then 'invalid_fare'
      when total_amount is not null and (total_amount::text in ('NaN', 'Infinity', '-Infinity') or total_amount < 0) then 'invalid_total_amount'
      when trip_distance is null or trip_distance::text in ('NaN', 'Infinity', '-Infinity') or trip_distance < 0 then 'invalid_distance'
      when passenger_count < 0 then 'invalid_passenger_count'
      else null
    end as rejection_reason
  from with_runs t
  left join {{ ref('stg_zones') }} pickup_zone on t.pickup_zone_id = pickup_zone.zone_id
  left join {{ ref('stg_zones') }} dropoff_zone on t.dropoff_zone_id = dropoff_zone.zone_id
)
select *,
  case when rejection_reason is null then pickup_local at time zone 'America/New_York' end as pickup_utc,
  case when rejection_reason is null then dropoff_local at time zone 'America/New_York' end as dropoff_utc
from validated
