with paired as (
  select m.trip_count,
         single.precipitation_mm as single_rain,
         local_site.precipitation_mm as local_rain
  from mart.demand_hourly m
  join dwh.dim_zone z on z.zone_id = m.pickup_zone_id
  join analysis.zone_weather_site zs on zs.zone_id = m.pickup_zone_id
  join analysis.weather_site_hour single on single.site='Manhattan' and single.weather_hour_utc=m.pickup_hour_utc
  join analysis.weather_site_hour local_site on local_site.site=zs.site and local_site.weather_hour_utc=m.pickup_hour_utc
  where true
  [[and m.pickup_date_key >= {{start_date}}]]
  [[and m.pickup_date_key <= {{end_date}}]]
  [[and lower(z.borough) = lower(btrim(cast({{borough}} as text)))]]
  [[and m.pickup_zone_id::text = cast({{zone}} as text)]]
  [[and m.service_id = {{service}}]]
), classified as (
  select 'Egy hely (Manhattan)' as modszer,
         case when single_rain > 0 then 'Csapadékos' else 'Száraz' end as idojaras,
         trip_count from paired
  union all
  select 'Öt hely (kerület szerint)' as modszer,
         case when local_rain > 0 then 'Csapadékos' else 'Száraz' end as idojaras,
         trip_count from paired
)
select modszer, idojaras, count(*) as aktiv_zona_szolgaltatas_orak,
       round(avg(trip_count)::numeric, 2) as atlag_fuvar_aktiv_zona_orankent
from classified group by 1,2 order by 1,2
