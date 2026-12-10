"""Source ingestion assets for the Taximeter development environment."""

import os
import subprocess

from dagster import (
    AssetExecutionContext,
    AssetSelection,
    Config,
    DefaultScheduleStatus,
    Definitions,
    In,
    MaterializeResult,
    MonthlyPartitionsDefinition,
    Nothing,
    Out,
    RunRequest,
    ScheduleDefinition,
    asset,
    define_asset_job,
    job,
    op,
)

from .ingestion import load

months = MonthlyPartitionsDefinition(start_date="2025-01-01", end_date="2025-07-01")


def trip_limit():
    return int(os.environ.get("TAXIMETER_TRIP_ROW_LIMIT", "10000"))


@asset(partitions_def=months, group_name="raw")
def yellow_trips(context: AssetExecutionContext) -> MaterializeResult:
    return MaterializeResult(metadata=load("yellow", context.partition_key, trip_limit()))


@asset(partitions_def=months, group_name="raw")
def green_trips(context: AssetExecutionContext) -> MaterializeResult:
    return MaterializeResult(metadata=load("green", context.partition_key, trip_limit()))


@asset(partitions_def=months, group_name="raw")
def hourly_weather(context: AssetExecutionContext) -> MaterializeResult:
    return MaterializeResult(metadata=load("weather", context.partition_key))


@asset(group_name="raw")
def taxi_zones() -> MaterializeResult:
    return MaterializeResult(metadata=load("zones", "all"))


class WarehouseConfig(Config):
    full_refresh: bool = False


@asset(deps=[yellow_trips, green_trips, hourly_weather, taxi_zones], group_name="warehouse")
def warehouse(context: AssetExecutionContext, config: WarehouseConfig) -> MaterializeResult:
    return _build_warehouse(context, config)


def _build_warehouse(context, config):
    from .ingestion import connection

    with connection() as conn, conn.cursor() as cur:
        conn.autocommit = True
        cur.execute("SELECT pg_advisory_lock(hashtextextended('taximeter:warehouse', 0))")
        cur.execute("""SELECT s.source FROM (VALUES ('yellow'), ('green'), ('weather'), ('zones')) AS s(source)
                       WHERE EXISTS (SELECT 1 FROM raw.source_records r WHERE r.source = s.source)""")
        present = {row[0] for row in cur.fetchall()}
        missing = {"yellow", "green", "weather", "zones"} - present
        if missing:
            raise ValueError(f"Load each raw source before building the warehouse; missing: {sorted(missing)}")
        output = f"/opt/dagster/home/dbt/{context.run_id}"
        command = ["/opt/dbt-venv/bin/dbt", "--log-path", f"{output}/logs", "build",
                   "--project-dir", "/opt/taximeter/dbt", "--profiles-dir", "/opt/taximeter/dbt",
                   "--target-path", f"{output}/target"]
        if config.full_refresh:
            command.append("--full-refresh")
        completed = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        context.log.info("dbt build output:\n%s", completed.stdout)
        if completed.returncode:
            raise RuntimeError(f"dbt build failed (exit code {completed.returncode})")
    return MaterializeResult(metadata={"dbt_artifacts": output})


@asset(deps=[warehouse], group_name="forecast")
def demand_forecast() -> MaterializeResult:
    from .forecast import run_forecast
    return MaterializeResult(metadata=run_forecast())


@asset(deps=[warehouse], group_name="weather_analysis")
def multisite_weather() -> MaterializeResult:
    from .multisite_weather import load_multisite_weather
    return MaterializeResult(metadata=load_multisite_weather())


monthly_job = define_asset_job(
    "load_monthly_sources",
    selection=AssetSelection.assets(yellow_trips, green_trips, hourly_weather),
    partitions_def=months,
)
zone_job = define_asset_job("load_taxi_zones", selection=AssetSelection.assets(taxi_zones))
warehouse_job = define_asset_job("build_warehouse", selection=AssetSelection.assets(warehouse))
forecast_job = define_asset_job("build_forecast", selection=AssetSelection.assets(demand_forecast))
multisite_weather_job = define_asset_job("load_multisite_weather", selection=AssetSelection.assets(multisite_weather))


def _historical_preflight(partition):
    """Fail before replacement if this full-history demonstration cannot run."""
    from .ingestion import connection, month_bounds

    month_bounds(partition)
    with connection() as conn, conn.cursor() as cur:
        cur.execute("""SELECT source, count(*) FROM (
          SELECT DISTINCT ON (source, partition_key) source, partition_key, source_rows, loaded_rows, rejected_rows, row_limit
          FROM raw.ingestion_runs WHERE status='success' AND source IN ('green','yellow','weather')
          ORDER BY source, partition_key, id DESC
        ) r WHERE partition_key BETWEEN '2025-01-01' AND '2025-06-01'
          AND (source='weather' OR (coalesce(row_limit,0)=0 AND loaded_rows+rejected_rows=source_rows))
        GROUP BY source""")
        counts = dict(cur.fetchall())
        if any(counts.get(source) != 6 for source in ('green', 'yellow', 'weather')):
            raise ValueError("Load all six complete 2025 taxi and weather partitions before historical refresh")
        cur.execute("SELECT EXISTS (SELECT 1 FROM raw.source_records WHERE source='zones' AND partition_key='all')")
        if not cur.fetchone()[0]:
            raise ValueError("Load taxi zones before historical refresh")


@op(config_schema={"month": str})
def selected_historical_month(context) -> str:
    partition = context.op_config['month']
    _historical_preflight(partition)
    return partition


@op(out=Out(Nothing))
def refresh_yellow(month: str):
    load('yellow', month, 0)


@op(out=Out(Nothing))
def refresh_green(month: str):
    load('green', month, 0)


@op(out=Out(Nothing))
def refresh_weather(month: str):
    load('weather', month)


@op(ins={'yellow': In(Nothing), 'green': In(Nothing), 'weather': In(Nothing)}, out=Out(Nothing))
def refresh_warehouse(context):
    _build_warehouse(context, WarehouseConfig())


@op(ins={'warehouse': In(Nothing)}, out=Out(Nothing))
def refresh_forecast():
    from .forecast import run_forecast
    run_forecast()


@job
def historical_refresh():
    """Reload a selected complete historical month, rebuild the warehouse, then forecast."""
    month = selected_historical_month()
    refresh_forecast(warehouse=refresh_warehouse(
        yellow=refresh_yellow(month), green=refresh_green(month), weather=refresh_weather(month)))


def scheduled_month(context):
    partition = os.environ.get("TAXIMETER_SCHEDULE_PARTITION", "2025-06-01")
    yield RunRequest(partition_key=partition, run_key=context.scheduled_execution_time.isoformat())


monthly_schedule = ScheduleDefinition(
    name="reload_selected_month",
    job=monthly_job,
    cron_schedule="0 9 1 * *",
    execution_timezone="America/New_York",
    execution_fn=scheduled_month,
    default_status=DefaultScheduleStatus.STOPPED,
    description="Optional monthly reload of the configured historical partition; stopped by default.",
)


def scheduled_historical_refresh(context):
    partition = os.environ.get('TAXIMETER_SCHEDULE_PARTITION', '2025-06-01')
    yield RunRequest(run_key=context.scheduled_execution_time.isoformat(),
                     run_config={'ops': {'selected_historical_month': {'config': {'month': partition}}}})


historical_refresh_schedule = ScheduleDefinition(
    name='refresh_historical_pipeline', job=historical_refresh, cron_schedule='0 9 1 * *',
    execution_timezone='America/New_York', execution_fn=scheduled_historical_refresh,
    default_status=DefaultScheduleStatus.STOPPED,
    description='Optional full-data historical reload, warehouse and forecast; stopped by default.',
)

defs = Definitions(
    assets=[yellow_trips, green_trips, hourly_weather, taxi_zones, warehouse, demand_forecast, multisite_weather],
    jobs=[monthly_job, zone_job, warehouse_job, forecast_job, multisite_weather_job, historical_refresh],
    schedules=[monthly_schedule, historical_refresh_schedule],
)
