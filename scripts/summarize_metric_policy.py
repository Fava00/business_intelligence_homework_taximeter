import csv,json,collections
from pathlib import Path
D=Path(__file__).resolve().parents[1] / 'reports/data_quality';parts={x['kind']:x['rows'] for x in map(json.loads,(D/'metric_sensitivity.jsonl').read_text(encoding='utf-8').splitlines())};baseline=parts['baseline'];pga=parts['alternatives']
flex=list(csv.DictReader((D/'flex_policy.csv').open(encoding='utf-8')));mon=list(csv.DictReader((D/'negative_money_policy.csv').open(encoding='utf-8')));zero=list(csv.DictReader((D/'zero_duration_profile.csv').open(encoding='utf-8')))
for a in pga:
 key=(a['service_id'],str(a['pickup_month'])[:7]);assert int(a['negative_added'])==sum(int(x['eligible_fare_only']) for x in mon if (x['service'],x['pickup_month'][:7])==key); assert int(a['zero_added'])==sum(int(x['eligible_zero']) for x in zero if (x['service'],x['pickup_month'][:7])==key)
 assert abs(float(a['negative_duration_sum'] or 0)-sum(float(x['eligible_fare_only_duration_sum'] or 0) for x in mon if (x['service'],x['pickup_month'][:7])==key)) < 0.05
 assert abs(float(a['zero_fare_sum'] or 0)-sum(float(x['eligible_fare_sum'] or 0) for x in zero if (x['service'],x['pickup_month'][:7])==key)) < 0.05
assert sum(int(x['n']) for x in baseline)==22861477
assert sum(int(x['flex_added']) for x in flex)==879127
assert sum(int(x['eligible_ignore_money']) for x in mon)==1323904
assert sum(int(x['eligible_zero']) for x in zero)==196586
scenarios=[]
for service in ('all','yellow','green'):
 for month in ('all','2025-01','2025-02','2025-03','2025-04','2025-05','2025-06'):
  bs=[x for x in baseline if (service=='all' or x['service_id']==service) and (month=='all' or str(x['pickup_month'])[:7]==month)]
  ff=[x for x in flex if (service=='all' or x['service']==service) and (month=='all' or x['pickup_month'][:7]==month)]
  mm=[x for x in mon if (service=='all' or x['service']==service) and (month=='all' or x['pickup_month'][:7]==month)]
  zz=[x for x in zero if (service=='all' or x['service']==service) and (month=='all' or x['pickup_month'][:7]==month)]
  n=sum(int(x['n']) for x in bs);fs=sum(float(x['fare_sum'] or 0) for x in bs);ds=sum(float(x['duration_sum'] or 0) for x in bs)
  fn=sum(int(x['flex_added']) for x in ff); fd=sum(float(x['flex_duration_sum'] or 0) for x in ff)
  mn=sum(int(x['eligible_ignore_money']) for x in mm);md=sum(float(x['eligible_duration_sum'] or 0) for x in mm)
  zn=sum(int(x['eligible_zero']) for x in zz);zf=sum(float(x['eligible_fare_sum'] or 0) for x in zz)
  for policy,trip,fc,fa,dc,du in [('strict',n,n,fs,n,ds),('flex_positive_total_count_and_duration',n+fn,n,fs,n+fn,ds+fd),('all_negative_monetary_ignored_count_and_duration',n+mn,n,fs,n+mn,ds+md),('zero_duration_count_and_fare',n+zn,n+zn,fs+zf,n,ds),('flex_and_zero_count_metric_specific',n+fn+zn,n+zn,fs+zf,n+fn,ds+fd)]:
   scenarios.append({'service':service,'pickup_month':month,'policy':policy,'trip_count':trip,'difference':trip-n,'difference_pct':(trip-n)/n*100 if n else None,'fare_n':fc,'avg_fare':fa/fc if fc else None,'duration_n':dc,'avg_duration_minutes':du/dc if dc else None})
out=D/'metric_policy_comparison.csv'
with out.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=scenarios[0]);w.writeheader();w.writerows(scenarios)
for x in scenarios:
 if x['service']=='all' and x['pickup_month']=='all': print(x)
print('Policy comparison saved:',len(scenarios),'service/month/scenario rows')

