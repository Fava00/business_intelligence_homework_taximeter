"""Reproduce source-level sensitivity tables for the Jan–Jun 2025 dataset."""

import argparse
import csv
import time
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "reports" / "data_quality"
SQL = ROOT / "reports" / "sql"
TASKS = (
    "negative_pair_full", "negative_pair_attributes", "negative_money_policy",
    "zero_duration_profile", "zero_duration_hourly", "flex_policy",
    "flex_characteristics", "flex_comparator",
)


def write_csv(path, rows):
    if not rows:
        raise RuntimeError(f"No results for {path.name}; refusing to overwrite it")
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", choices=TASKS, help="Default: all tables")
    args = parser.parse_args()
    temp_dir = ROOT / "tmp" / "duckdb_rule_audit"
    temp_dir.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect()
    connection.execute("SET memory_limit='768MB'")
    connection.execute("SET threads=2")
    connection.execute("SET max_temp_directory_size='2GiB'")
    connection.execute("SET temp_directory = ?", [str(temp_dir)])

    for task in args.tasks or TASKS:
        start = time.monotonic()
        sql_file = "flex_policy_characteristics" if task == "flex_characteristics" else task
        template = (SQL / f"{sql_file}.sql").read_text(encoding="utf-8-sig")
        rows = []
        if task in ("flex_characteristics", "flex_comparator"):
            path = ROOT / "data/archive/trips/yellow/yellow_tripdata_2025-0[1-6].parquet"
            result = connection.execute(template, {"path": str(path)})
            names = [column[0] for column in result.description]
            rows.extend(dict(zip(names, record)) for record in result.fetchall())
        else:
            for service in ("yellow", "green"):
                for number in range(1, 7):
                    month = f"2025-{number:02d}"
                    path = ROOT / "data" / "archive" / "trips" / service / f"{service}_tripdata_{month}.parquet"
                    if not path.is_file():
                        raise FileNotFoundError(path)
                    sql = template
                    if service == "green":
                        sql = sql.replace("tpep_pickup_datetime", "lpep_pickup_datetime").replace("tpep_dropoff_datetime", "lpep_dropoff_datetime")
                    result = connection.execute(sql, {"path": str(path)})
                    names = [column[0] for column in result.description]
                    records = result.fetchall()
                    negative_total = None
                    if task == "negative_pair_full":
                        negative_total = connection.execute("SELECT count(*) FROM read_parquet(?) WHERE fare_amount < 0", [str(path)]).fetchone()[0]
                    for record in records:
                        row = {"service": service, "source_month": month}
                        if negative_total is not None:
                            row["negative_total"] = negative_total
                        row.update(zip(names, record))
                        rows.append(row)
                    print(f"{task}: {service} {month}", flush=True)
        write_csv(OUTPUT / f"{task}.csv", rows)
        print(f"Saved {task}: {len(rows)} groups in {time.monotonic() - start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
