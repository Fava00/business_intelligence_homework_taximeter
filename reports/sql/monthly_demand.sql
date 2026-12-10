select date_trunc('month', m.pickup_date_key::timestamp)::date as honap,
       (date_trunc('month', m.pickup_date_key::timestamp) + interval '1 month - 1 day')::date as honap_vege,
       sum(m.trip_count) as fuvarszam
from mart.demand_hourly m join dwh.dim_zone z on z.zone_id = m.pickup_zone_id
where true
[[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
[[and m.pickup_zone_id::text = cast({{zone}} as text)]]
[[and m.service_id = {{service}}]]
group by 1, 2 order by 1
