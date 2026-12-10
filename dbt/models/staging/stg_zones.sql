select
  (payload ->> 'LocationID')::integer as zone_id,
  payload ->> 'Borough' as borough,
  payload ->> 'Zone' as zone_name,
  payload ->> 'service_zone' as service_zone
from {{ source('raw', 'source_records') }}
where source = 'zones'
