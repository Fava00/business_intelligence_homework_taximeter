WITH t AS (
 SELECT VendorID AS vendor, payment_type, tpep_pickup_datetime AS pickup,
        tpep_dropoff_datetime AS dropoff,PULocationID AS pu,DOLocationID AS do_id,
        fare_amount AS fare,total_amount AS total,trip_distance AS distance,passenger_count AS passengers
 FROM read_parquet($path)
 WHERE tpep_pickup_datetime=tpep_dropoff_datetime
   AND tpep_pickup_datetime >= timestamp '2025-01-01' AND tpep_pickup_datetime < timestamp '2025-07-01'
   AND NOT (tpep_pickup_datetime >= timestamp '2025-03-09 02:00:00' AND tpep_pickup_datetime < timestamp '2025-03-09 03:00:00')
), marked AS (
 SELECT *, (pu BETWEEN 1 AND 265 AND do_id BETWEEN 1 AND 265
             AND fare IS NOT NULL AND isfinite(fare) AND fare>=0
             AND (total IS NULL OR (isfinite(total) AND total>=0))
             AND distance IS NOT NULL AND isfinite(distance) AND distance>=0
             AND (passengers IS NULL OR passengers>=0)) AS other_valid
 FROM t
)
SELECT extract(hour FROM pickup)::integer AS pickup_hour,
       count(*) AS n, count(*) FILTER (WHERE other_valid) AS eligible_zero,
       count(*) FILTER (WHERE other_valid AND extract(minute FROM pickup)=0 AND extract(second FROM pickup)=0) AS eligible_at_exact_hour,
       count(*) FILTER (WHERE other_valid AND distance>0 AND pu<>do_id) AS eligible_different_zone_positive_distance
FROM marked GROUP BY 1 ORDER BY 1;
