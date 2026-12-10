select z.borough as kerulet, z.zone_name as zona, f.service_id as szolgaltatas,
       round(avg(abs(f.actual-f.baseline))::numeric, 3) as baseline_mae,
       round(avg(abs(f.actual-f.model))::numeric, 3) as modell_mae,
       case when avg(abs(f.actual-f.baseline)) < avg(abs(f.actual-f.model)) then 'baseline'
            when avg(abs(f.actual-f.model)) < avg(abs(f.actual-f.baseline)) then 'modell'
            else 'azonos' end as jobb_modszer,
       count(*) as ertekelt_orak,
       round(avg(f.actual)::numeric, 2) as atlagos_tenyleges_fuvarszam,
       f.zone_id as zona_azonosito
from forecast.demand_hourly f join dwh.dim_zone z on z.zone_id = f.zone_id
where f.sample_type = 'test'
[[and f.forecast_date >= {{start_date}}]]
[[and f.forecast_date <= {{end_date}}]]
[[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
[[and f.zone_id::text = cast({{zone}} as text)]]
[[and f.service_id = {{service}}]]
group by z.borough, z.zone_name, f.service_id, f.zone_id
order by avg(f.actual) desc, f.zone_id, f.service_id
