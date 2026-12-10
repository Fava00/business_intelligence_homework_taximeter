select d::date as date_key,
  extract(year from d)::integer as year,
  extract(month from d)::integer as month,
  extract(day from d)::integer as day,
  extract(isodow from d)::integer as iso_day_of_week,
  to_char(d, 'Day') as day_name,
  extract(isodow from d) in (6, 7) as is_weekend
from generate_series(timestamp '2024-12-31', timestamp '2025-07-01', interval '1 day') as dates(d)
