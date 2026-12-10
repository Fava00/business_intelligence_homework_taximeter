BEGIN;
SET LOCAL work_mem = '32MB';
SET LOCAL max_parallel_workers_per_gather = 0;
SET LOCAL temp_file_limit = '2GB';

CREATE TEMP TABLE metric_candidates ON COMMIT DROP AS
SELECT r.service_id, r.source_partition, r.rejection_reason,
       r.pickup_local, r.dropoff_local, r.pickup_zone_id, r.dropoff_zone_id,
       r.fare_amount, r.total_amount, r.trip_distance, r.passenger_count,
       (pz.zone_id IS NOT NULL AND dz.zone_id IS NOT NULL) AS zones_valid,
       (r.fare_amount IS NOT NULL AND r.fare_amount::text NOT IN ('NaN','Infinity','-Infinity') AND r.fare_amount >= 0) AS fare_valid,
       (r.total_amount IS NULL OR (r.total_amount::text NOT IN ('NaN','Infinity','-Infinity') AND r.total_amount >= 0)) AS total_valid,
       (r.trip_distance IS NOT NULL AND r.trip_distance::text NOT IN ('NaN','Infinity','-Infinity') AND r.trip_distance >= 0) AS distance_valid,
       (r.passenger_count IS NULL OR r.passenger_count >= 0) AS passenger_valid
FROM staging.stg_trip_rejections r
LEFT JOIN dwh.dim_zone pz ON pz.zone_id=r.pickup_zone_id
LEFT JOIN dwh.dim_zone dz ON dz.zone_id=r.dropoff_zone_id
WHERE r.rejection_reason IN ('invalid_fare','nonpositive_local_duration');

ANALYZE metric_candidates;

SELECT json_build_object('kind','cohort', 'rows',coalesce(json_agg(row_to_json(x)), '[]'::json))::text
FROM (
 SELECT service_id, rejection_reason, count(*) AS n,
        count(*) FILTER (WHERE fare_amount < 0) AS negative_fare,
        count(*) FILTER (WHERE total_amount < 0) AS negative_total,
        count(*) FILTER (WHERE total_amount IS NULL) AS missing_total,
        count(*) FILTER (WHERE trip_distance > 0) AS positive_distance,
        count(*) FILTER (WHERE trip_distance = 0) AS zero_distance,
        count(*) FILTER (WHERE trip_distance IS NULL) AS missing_distance,
        count(*) FILTER (WHERE pickup_zone_id=dropoff_zone_id) AS same_zone,
        count(*) FILTER (WHERE pickup_zone_id<>dropoff_zone_id) AS different_zone,
        count(*) FILTER (WHERE pickup_local=dropoff_local) AS equal_timestamp,
        count(*) FILTER (WHERE dropoff_local<pickup_local) AS backwards_timestamp,
        count(*) FILTER (WHERE zones_valid AND total_valid AND distance_valid AND passenger_valid) AS other_fields_valid,
        count(*) FILTER (WHERE zones_valid AND fare_valid AND total_valid AND distance_valid AND passenger_valid) AS all_other_fields_valid,
        count(*) FILTER (WHERE zones_valid AND fare_valid AND total_valid AND distance_valid AND passenger_valid AND pickup_local=dropoff_local) AS eligible_zero_duration,
        count(*) FILTER (WHERE zones_valid AND total_valid AND distance_valid AND passenger_valid AND fare_amount<0) AS eligible_negative_fare
 FROM metric_candidates GROUP BY 1,2 ORDER BY 1,2
) x;

SELECT json_build_object('kind','baseline', 'rows',coalesce(json_agg(row_to_json(x)), '[]'::json))::text
FROM (
 SELECT service_id, date_trunc('month',pickup_date_key)::date AS pickup_month,
        sum(trip_count)::bigint AS n,
        sum(avg_fare_amount*trip_count) AS fare_sum,
        sum(avg_duration_minutes*trip_count) AS duration_sum
 FROM mart.demand_hourly GROUP BY 1,2 ORDER BY 1,2
) x;

SELECT json_build_object('kind','alternatives', 'rows',coalesce(json_agg(row_to_json(x)), '[]'::json))::text
FROM (
 SELECT service_id, date_trunc('month',pickup_local)::date AS pickup_month,
        count(*) FILTER (WHERE rejection_reason='invalid_fare' AND fare_amount<0 AND zones_valid AND total_valid AND distance_valid AND passenger_valid) AS negative_added,
        sum(extract(epoch FROM ((dropoff_local AT TIME ZONE 'America/New_York')-(pickup_local AT TIME ZONE 'America/New_York')))/60.0)
          FILTER (WHERE rejection_reason='invalid_fare' AND fare_amount<0 AND zones_valid AND total_valid AND distance_valid AND passenger_valid) AS negative_duration_sum,
        count(*) FILTER (WHERE rejection_reason='nonpositive_local_duration' AND pickup_local=dropoff_local AND zones_valid AND fare_valid AND total_valid AND distance_valid AND passenger_valid) AS zero_added,
        sum(fare_amount) FILTER (WHERE rejection_reason='nonpositive_local_duration' AND pickup_local=dropoff_local AND zones_valid AND fare_valid AND total_valid AND distance_valid AND passenger_valid) AS zero_fare_sum
 FROM metric_candidates GROUP BY 1,2 ORDER BY 1,2
) x;
COMMIT;
