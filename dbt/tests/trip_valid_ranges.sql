select * from {{ ref('fact_trip') }}
where duration_minutes <= 0 or duration_minutes > 1440
   or fare_amount < 0 or total_amount < 0 or trip_distance < 0 or passenger_count < 0
   or pickup_utc is null or dropoff_utc is null
