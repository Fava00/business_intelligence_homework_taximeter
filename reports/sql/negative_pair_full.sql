WITH negative AS (
  SELECT VendorID, tpep_pickup_datetime AS pickup, tpep_dropoff_datetime AS dropoff,
         PULocationID AS pu, DOLocationID AS do_id, trip_distance AS distance,
         fare_amount AS fare, total_amount AS total
  FROM read_parquet($path)
  WHERE fare_amount < 0 AND VendorID IS NOT NULL
    AND tpep_pickup_datetime IS NOT NULL AND tpep_dropoff_datetime IS NOT NULL
    AND PULocationID IS NOT NULL AND DOLocationID IS NOT NULL AND trip_distance IS NOT NULL
), positive AS (
  SELECT VendorID, tpep_pickup_datetime AS pickup, tpep_dropoff_datetime AS dropoff,
         PULocationID AS pu, DOLocationID AS do_id, trip_distance AS distance,
         fare_amount AS fare, total_amount AS total
  FROM read_parquet($path) WHERE fare_amount > 0
)
SELECT count(*) AS negative_eligible_key,
 count(*) FILTER (WHERE EXISTS (SELECT 1 FROM positive p WHERE p.VendorID=n.VendorID AND p.pickup=n.pickup AND p.dropoff=n.dropoff AND p.pu=n.pu AND p.do_id=n.do_id AND p.distance=n.distance AND p.fare=-n.fare)) AS matching_positive_key,
 count(*) FILTER (WHERE EXISTS (SELECT 1 FROM positive p WHERE p.VendorID=n.VendorID AND p.pickup=n.pickup AND p.dropoff=n.dropoff AND p.pu=n.pu AND p.do_id=n.do_id AND p.distance=n.distance AND p.fare=-n.fare AND p.total=-n.total)) AS matching_key_and_opposite_total
FROM negative n;
