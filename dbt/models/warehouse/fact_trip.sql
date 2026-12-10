{{ config(materialized='incremental', incremental_strategy='append',
          pre_hook='{{ delete_changed_trip_partitions() }}',
          indexes=[{'columns': ['service_id', 'source_partition']}, {'columns': ['trip_id'], 'unique': true}]) }}
{% if is_incremental() %}
with loaded_partitions as (
  select service_id, source_partition, max(source_run_id) as run_id
  from {{ this }} group by 1, 2
)
{% endif %}
select
  t.trip_id, t.service_id, t.source_partition, t.source_row, t.run_id as source_run_id,
  t.zone_run_id,
  t.pickup_local, t.dropoff_local, t.pickup_utc, t.dropoff_utc,
  t.pickup_local::date as pickup_date_key,
  extract(hour from t.pickup_local)::integer as pickup_hour_key,
  t.pickup_zone_id, t.dropoff_zone_id, t.passenger_count, t.trip_distance,
  t.fare_amount, t.total_amount,
  extract(epoch from (t.dropoff_utc - t.pickup_utc)) / 60.0 as duration_minutes
from {{ ref('stg_trips') }} as t
{% if is_incremental() %}
left join loaded_partitions loaded on loaded.service_id = t.service_id
  and loaded.source_partition = t.source_partition
{% endif %}
where rejection_reason is null
{% if is_incremental() %}
  and t.run_id > coalesce(loaded.run_id, 0)
{% endif %}
