select f.forecast_date as nap, f.hour as ora, z.borough as kerulet, z.zone_name as zona,
       f.zone_id as zona_azonosito, f.service_id as szolgaltatas,
       case when e.model_mae < e.baseline_mae then 'modell' else 'baseline' end as valasztott_modszer,
       round((case when e.model_mae < e.baseline_mae then f.model else f.baseline end)::numeric, 1) as becsult_fuvarszam,
       round(f.baseline::numeric, 1) as historikus_baseline,
       round(f.model::numeric, 1) as modell_becsles
from forecast.demand_hourly f join dwh.dim_zone z on z.zone_id=f.zone_id
cross join forecast.evaluation e
where f.sample_type = 'forecast'
[[and f.forecast_date >= {{start_date}}]]
[[and f.forecast_date <= {{end_date}}]]
[[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
[[and f.zone_id::text = cast({{zone}} as text)]]
[[and f.service_id = {{service}}]]
order by (case when e.model_mae < e.baseline_mae then f.model else f.baseline end) desc, f.zone_id, f.hour
limit 100
