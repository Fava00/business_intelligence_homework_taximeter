with times as (
  select source as service, partition_key as source_month,
    (payload ->> case when source='yellow' then 'tpep_pickup_datetime' else 'lpep_pickup_datetime' end)::timestamp as pickup_local,
    (payload ->> case when source='yellow' then 'tpep_dropoff_datetime' else 'lpep_dropoff_datetime' end)::timestamp as dropoff_local
  from raw.source_records where source in ('green','yellow')
), eligible as (
  select * from times
  where pickup_local is not null and dropoff_local is not null
    and pickup_local >= timestamp '2025-01-01' and pickup_local < timestamp '2025-07-01'
    and dropoff_local <= pickup_local
    and ((pickup_local at time zone 'America/New_York') at time zone 'America/New_York') = pickup_local
    and (((pickup_local at time zone 'America/New_York') + interval '1 hour') at time zone 'America/New_York') <> pickup_local
    and (((pickup_local at time zone 'America/New_York') - interval '1 hour') at time zone 'America/New_York') <> pickup_local
    and ((dropoff_local at time zone 'America/New_York') at time zone 'America/New_York') = dropoff_local
    and (((dropoff_local at time zone 'America/New_York') + interval '1 hour') at time zone 'America/New_York') <> dropoff_local
    and (((dropoff_local at time zone 'America/New_York') - interval '1 hour') at time zone 'America/New_York') <> dropoff_local
)
select service, source_month, count(*) filter (where dropoff_local=pickup_local) as equal_timestamps,
       count(*) filter (where dropoff_local<pickup_local) as backwards_timestamps
from eligible group by 1,2 order by 1,2;
