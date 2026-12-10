select round(sum(m.avg_fare_amount * m.trip_count) / nullif(sum(m.trip_count), 0), 2) as atlag_viteldij_usd
from mart.demand_hourly m join dwh.dim_zone z on z.zone_id = m.pickup_zone_id
where true
[[and m.pickup_date_key >= {{start_date}}]]
[[and m.pickup_date_key <= {{end_date}}]]
[[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
[[and m.pickup_zone_id::text = cast({{zone}} as text)]]
[[and m.service_id = {{service}}]]
