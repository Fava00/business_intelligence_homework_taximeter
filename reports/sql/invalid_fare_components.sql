select source as service, partition_key as source_month,
       count(*) filter (where payload ->> 'fare_amount' is null) as missing_fare,
       count(*) filter (where payload ->> 'fare_amount' in ('NaN','Infinity','-Infinity')) as nonfinite_fare,
       count(*) filter (where payload ->> 'fare_amount' not in ('NaN','Infinity','-Infinity')
                         and (payload ->> 'fare_amount')::numeric < 0) as negative_fare
from raw.source_records
where source in ('yellow','green')
group by 1,2 order by 1,2;
