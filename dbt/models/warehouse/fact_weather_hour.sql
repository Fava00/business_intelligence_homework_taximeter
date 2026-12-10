select weather_hour_utc,
  (weather_hour_utc at time zone 'America/New_York') as weather_local,
  (weather_hour_utc at time zone 'America/New_York')::date as date_key,
  extract(hour from weather_hour_utc at time zone 'America/New_York')::integer as hour_key,
  latitude, longitude, temperature_c, precipitation_mm, wind_speed_kmh
from {{ ref('stg_weather') }}
