{% macro delete_changed_trip_partitions() %}
  {% if is_incremental() %}
    delete from {{ this }} as existing
    using (
      select source, partition_key, max(id) as run_id
      from {{ source('raw', 'ingestion_runs') }}
      where status = 'success' and source in ('yellow', 'green')
      group by source, partition_key
    ) as latest
    where existing.service_id = latest.source
      and existing.source_partition = latest.partition_key
      and (existing.source_run_id < latest.run_id
        or existing.zone_run_id < (select max(id) from {{ source('raw', 'ingestion_runs') }}
                                   where status = 'success' and source = 'zones'))
  {% else %}
    select 1
  {% endif %}
{% endmacro %}
