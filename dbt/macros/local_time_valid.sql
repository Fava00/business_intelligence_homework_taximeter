{% macro local_time_valid(ts) -%}
  ({{ ts }} is not null
   and (({{ ts }} at time zone 'America/New_York') at time zone 'America/New_York') = {{ ts }}
   and ((({{ ts }} at time zone 'America/New_York') + interval '1 hour') at time zone 'America/New_York') <> {{ ts }}
   and ((({{ ts }} at time zone 'America/New_York') - interval '1 hour') at time zone 'America/New_York') <> {{ ts }})
{%- endmacro %}
