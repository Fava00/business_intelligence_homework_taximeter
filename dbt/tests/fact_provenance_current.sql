with latest as (
  select source, partition_key, max(id) as run_id
  from {{ source('raw', 'ingestion_runs') }}
  where status = 'success' group by 1, 2
), zone as (
  select max(id) as run_id from {{ source('raw', 'ingestion_runs') }}
  where status = 'success' and source = 'zones'
)
select fact.trip_id from {{ ref('fact_trip') }} fact
join latest on latest.source = fact.service_id and latest.partition_key = fact.source_partition
cross join zone
where fact.source_run_id <> latest.run_id or fact.zone_run_id <> zone.run_id
