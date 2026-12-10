select case when m.precipitation_mm = 0 then 'Száraz'
            when m.precipitation_mm > 0 then 'Csapadékos' else 'Nincs adat' end as idojaras,
       round(sum(m.trip_count)::numeric / nullif(count(distinct m.pickup_hour_utc), 0), 1) as fuvar_aktiv_orankent
from mart.demand_hourly m join dwh.dim_zone z on z.zone_id = m.pickup_zone_id
where true
[[and m.pickup_date_key >= {{start_date}}]]
[[and m.pickup_date_key <= {{end_date}}]]
[[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
[[and m.pickup_zone_id::text = cast({{zone}} as text)]]
[[and m.service_id = {{service}}]]
group by 1 order by 1
