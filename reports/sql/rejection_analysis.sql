with latest as (
    select distinct on (source, partition_key)
        source, partition_key, source_rows, loaded_rows, rejected_rows as ingestion_rejected_rows
    from raw.ingestion_runs
    where status = 'success' and source in ('yellow', 'green')
    order by source, partition_key, id desc
), rejected as (
    select service_id, source_partition, rejection_reason, count(*)::bigint as rejected_rows
    from staging.stg_trip_rejections
    group by 1, 2, 3
)
select l.source as service, l.partition_key as source_month,
       l.source_rows, l.loaded_rows, l.ingestion_rejected_rows,
       r.rejection_reason, coalesce(r.rejected_rows, 0) as rejected_rows,
       round(100.0 * coalesce(r.rejected_rows, 0) / nullif(l.loaded_rows, 0), 4) as pct_loaded_rows
from latest l
left join rejected r on r.service_id = l.source and r.source_partition = l.partition_key
order by l.source, l.partition_key, r.rejected_rows desc, r.rejection_reason;
