select (f.forecast_date + f.hour * interval '1 hour') as helyi_ido,
       sum(f.actual) as tenyleges, sum(f.baseline) as baseline, sum(f.model) as modell
from forecast.demand_hourly f join dwh.dim_zone z on z.zone_id=f.zone_id
where f.sample_type = 'test'
[[and f.forecast_date >= {{start_date}}]]
[[and f.forecast_date <= {{end_date}}]]
[[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
[[and f.zone_id::text = cast({{zone}} as text)]]
[[and f.service_id = {{service}}]]
group by 1 order by 1
