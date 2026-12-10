WITH typed AS (
 SELECT VendorID, tpep_pickup_datetime AS pickup, tpep_dropoff_datetime AS dropoff,
        PULocationID AS pu, DOLocationID AS do_id, fare_amount AS fare,
        total_amount AS total, trip_distance AS distance, passenger_count AS passengers
 FROM read_parquet($path)
 WHERE fare_amount < 0
), prior AS (
 SELECT *, epoch(timezone('America/New_York',dropoff)-timezone('America/New_York',pickup))/60.0 AS minutes
 FROM typed
 WHERE pickup >= timestamp '2025-01-01' AND pickup < timestamp '2025-07-01'
   AND dropoff IS NOT NULL AND dropoff > pickup AND dropoff-pickup <= interval '25 hours'
   AND NOT (pickup >= timestamp '2025-03-09 02:00:00' AND pickup < timestamp '2025-03-09 03:00:00')
   AND NOT (dropoff >= timestamp '2025-03-09 02:00:00' AND dropoff < timestamp '2025-03-09 03:00:00')
   AND pu BETWEEN 1 AND 265 AND do_id BETWEEN 1 AND 265
), classified AS (
 SELECT *, (distance IS NOT NULL AND isfinite(distance) AND distance >= 0
            AND (passengers IS NULL OR passengers >= 0)) AS nonmoney_valid,
           (total IS NULL OR (isfinite(total) AND total>=0)) AS total_valid
 FROM prior WHERE minutes <= 1440
)
SELECT CAST(date_trunc('month',pickup) AS date) AS pickup_month,
 count(*) AS first_negative_fare,
 count(*) FILTER (WHERE nonmoney_valid) AS eligible_ignore_money,
 sum(minutes) FILTER (WHERE nonmoney_valid) AS eligible_duration_sum,
 count(*) FILTER (WHERE nonmoney_valid AND total_valid) AS eligible_fare_only,
 sum(minutes) FILTER (WHERE nonmoney_valid AND total_valid) AS eligible_fare_only_duration_sum,
 count(*) FILTER (WHERE NOT total_valid) AS invalid_total,
 count(*) FILTER (WHERE NOT nonmoney_valid) AS invalid_nonmoney
FROM classified GROUP BY 1 ORDER BY 1;
