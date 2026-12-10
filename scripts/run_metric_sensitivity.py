"""Reproduce PostgreSQL sensitivity aggregates without changing persistent data."""

import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sql = (ROOT / "reports/sql/metric_sensitivity.sql").read_text(encoding="utf-8-sig")
started = time.monotonic()
result = subprocess.run(
    ["docker", "compose", "exec", "-T", "postgres", "psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-U", "taximeter", "-d", "taximeter"],
    cwd=ROOT, input=sql, capture_output=True, text=True, encoding="utf-8",
)
if result.returncode:
    raise SystemExit(result.stderr)
output = ROOT / "reports/data_quality/metric_sensitivity.jsonl"
temporary = output.with_suffix(".jsonl.tmp")
temporary.write_text(result.stdout, encoding="utf-8")
temporary.replace(output)
print(f"PostgreSQL comparison completed in {time.monotonic() - started:.1f}s")
