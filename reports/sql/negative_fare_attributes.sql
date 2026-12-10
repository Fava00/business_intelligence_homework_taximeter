select source as service, coalesce(payload ->> 'VendorID', '<missing>') as vendor_id,
       coalesce(payload ->> 'payment_type', '<missing>') as payment_type,
       count(*) as negative_fare_rows
from raw.source_records
where source in ('yellow','green') and payload ->> 'fare_amount' not in ('NaN','Infinity','-Infinity')
  and (payload ->> 'fare_amount')::numeric < 0
group by 1,2,3 order by negative_fare_rows desc,1,2,3;
