with latest as (
  select distinct on (source, partition_key)
    source, partition_key, source_rows, loaded_rows, rejected_rows, row_limit
  from {{ source('raw', 'ingestion_runs') }}
  where status = 'success'
  order by source, partition_key, id desc
), counts as (
  select source, partition_key, count(*) as row_count
  from {{ source('raw', 'source_records') }} group by 1, 2
)
select latest.* from latest
left join counts using (source, partition_key)
where coalesce(counts.row_count, 0) <> latest.loaded_rows
   or latest.loaded_rows + latest.rejected_rows <>
      case when latest.source in ('yellow', 'green') and latest.row_limit > 0
           then least(latest.source_rows, latest.row_limit) else latest.source_rows end
