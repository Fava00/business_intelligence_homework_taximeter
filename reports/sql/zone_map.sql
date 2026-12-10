select m.pickup_zone_id::text as locationid, z.borough as borough, sum(m.trip_count) as fuvarszam
from mart.demand_hourly m join dwh.dim_zone z on z.zone_id = m.pickup_zone_id
where true
[[and m.pickup_date_key >= {{start_date}}]]
[[and m.pickup_date_key <= {{end_date}}]]
[[and m.service_id = {{service}}]]
group by 1, 2
