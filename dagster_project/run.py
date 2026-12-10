"""Run a source job from the Dagster container."""

import argparse

from dagster import DagsterInstance

from . import defs
from .ingestion import month_bounds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", choices=("monthly", "zones", "warehouse", "forecast", "historical-refresh", "weather-sites"))
    parser.add_argument("--month", help="Month to load, e.g. 2025-01")
    parser.add_argument("--full-refresh", action="store_true", help="Rebuild all warehouse partitions")
    args = parser.parse_args()
    if args.full_refresh and args.job != "warehouse":
        parser.error("--full-refresh is only available for the warehouse job")
    if args.job in ("monthly", "historical-refresh"):
        if not args.month:
            parser.error(f"{args.job} requires --month YYYY-MM")
        partition = args.month + "-01"
        try:
            month_bounds(partition)
        except ValueError as exc:
            parser.error(str(exc))
        job = defs.resolve_job_def("load_monthly_sources" if args.job == "monthly" else "historical_refresh")
    else:
        if args.month:
            parser.error(f"{args.job} does not accept --month")
        partition = None
        job = defs.resolve_job_def({"zones": "load_taxi_zones", "warehouse": "build_warehouse", "forecast": "build_forecast", "weather-sites": "load_multisite_weather"}[args.job])
    with DagsterInstance.get() as instance:
        run_config = {"ops": {"warehouse": {"config": {"full_refresh": args.full_refresh}}}} if args.job == "warehouse" else None
        if args.job == "historical-refresh":
            run_config = {"ops": {"selected_historical_month": {"config": {"month": partition}}}}
        result = job.execute_in_process(instance=instance, partition_key=partition if args.job == 'monthly' else None,
                                        run_config=run_config, raise_on_error=False)
    if not result.success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
