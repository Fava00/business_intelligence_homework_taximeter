select * from {{ ref('fact_weather_hour') }}
where precipitation_mm < 0 or wind_speed_kmh < 0
