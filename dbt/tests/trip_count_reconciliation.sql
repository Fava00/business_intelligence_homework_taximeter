with raw_counts as (
  select source, partition_key, count(*) as n
  from {{ source('raw', 'source_records') }}
  where source in ('yellow', 'green')
  group by 1, 2
), transformed as (
  select service_id, source_partition, count(*) as n
  from {{ ref('stg_trips') }} group by 1, 2
), facts as (
  select service_id, source_partition, count(*) as n
  from {{ ref('fact_trip') }} group by 1, 2
), rejected as (
  select service_id, source_partition, count(*) as n
  from {{ ref('stg_trip_rejections') }} group by 1, 2
)
select r.source, r.partition_key, r.n, t.n as staged,
  coalesce(f.n, 0) as facts, coalesce(x.n, 0) as rejected
from raw_counts r
left join transformed t on t.service_id = r.source and t.source_partition = r.partition_key
left join facts f on f.service_id = r.source and f.source_partition = r.partition_key
left join rejected x on x.service_id = r.source and x.source_partition = r.partition_key
where r.n <> coalesce(t.n, 0) or r.n <> coalesce(f.n, 0) + coalesce(x.n, 0)
