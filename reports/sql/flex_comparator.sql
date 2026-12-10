WITH typed AS (
 SELECT VendorID, tpep_pickup_datetime AS pickup, tpep_dropoff_datetime AS dropoff,
        PULocationID AS pu, DOLocationID AS do_id, fare_amount AS fare,
        total_amount AS total, trip_distance AS distance, passenger_count AS passengers, payment_type
 FROM read_parquet($path)
 WHERE fare_amount >= 0 AND isfinite(fare_amount)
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
SELECT count(*) AS n, avg(minutes) AS avg_duration, median(minutes) AS median_duration,
 avg(distance) AS avg_distance, median(distance) AS median_distance,
 count(*) FILTER (WHERE distance>0) AS positive_distance,
 count(*) FILTER (WHERE pu<>do_id) AS different_zone,
 avg(total) AS avg_total, median(total) AS median_total,
 avg(fare) AS avg_fare, median(fare) AS median_fare
 FROM classified WHERE nonmoney_valid AND total>0 AND payment_type=0;