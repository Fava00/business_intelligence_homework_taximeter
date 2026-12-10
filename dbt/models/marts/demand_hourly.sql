with trips as (
  select
    date_trunc('hour', pickup_utc, 'UTC') as pickup_hour_utc,
    date_trunc('hour', pickup_local) as pickup_hour_local,
    pickup_date_key, pickup_hour_key, pickup_zone_id, service_id,
    count(*)::bigint as trip_count,
    avg(duration_minutes) as avg_duration_minutes,
    avg(fare_amount) as avg_fare_amount,
    avg(trip_distance) as avg_trip_distance
  from {{ ref('fact_trip') }}
  group by 1, 2, 3, 4, 5, 6
)
select trips.*, weather.temperature_c, weather.precipitation_mm, weather.wind_speed_kmh
from trips
left join {{ ref('fact_weather_hour') }} weather
  on trips.pickup_hour_utc = weather.weather_hour_utc
