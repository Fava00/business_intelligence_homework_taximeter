with rows as (
  select
    (payload ->> 'time_utc')::timestamptz as weather_hour_utc,
    (payload ->> 'latitude')::numeric as latitude,
    (payload ->> 'longitude')::numeric as longitude,
    (payload ->> 'temperature_2m')::numeric as temperature_c,
    (payload ->> 'precipitation')::numeric as precipitation_mm,
    (payload ->> 'wind_speed_10m')::numeric as wind_speed_kmh,
    row_number() over (partition by payload ->> 'time_utc' order by partition_key desc, source_row desc) as row_rank
  from {{ source('raw', 'source_records') }}
  where source = 'weather'
)
select weather_hour_utc, latitude, longitude, temperature_c, precipitation_mm, wind_speed_kmh
from rows where row_rank = 1
