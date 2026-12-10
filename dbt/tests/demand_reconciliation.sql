select 1 where (select count(*) from {{ ref('fact_trip') }}) <>
  (select coalesce(sum(trip_count), 0) from {{ ref('demand_hourly') }})
