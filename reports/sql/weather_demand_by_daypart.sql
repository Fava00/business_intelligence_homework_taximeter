with hourly as (
  select m.pickup_date_key as nap, m.pickup_hour_key as ora, m.pickup_hour_utc,
         case when m.precipitation_mm = 0 then 'Száraz'
              when m.precipitation_mm > 0 then 'Csapadékos' else 'Nincs adat' end as idojaras,
         sum(m.trip_count) as fuvarszam
  from mart.demand_hourly m join dwh.dim_zone z on z.zone_id = m.pickup_zone_id
  where true
  [[and m.pickup_date_key >= {{start_date}}]]
  [[and m.pickup_date_key <= {{end_date}}]]
  [[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
  [[and m.pickup_zone_id::text = cast({{zone}} as text)]]
  [[and m.service_id = {{service}}]]
  group by 1, 2, 3, 4
), dayparts as (
  select nap, ora / 6 as napszak_sorrend, idojaras, fuvarszam from hourly
)
select nap, (array['00–05 Éjszaka', '06–11 Reggel', '12–17 Délután', '18–23 Este'])[napszak_sorrend + 1] as napszak,
       idojaras, count(*) as aktiv_orak,
       sum(fuvarszam) as fuvarszam, round(avg(fuvarszam), 1) as atlag_fuvar_aktiv_orankent
from dayparts group by nap, napszak_sorrend, idojaras
order by nap desc, napszak_sorrend, idojaras
