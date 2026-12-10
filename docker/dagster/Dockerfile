FROM python:3.12.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DAGSTER_HOME=/opt/dagster/home

WORKDIR /opt/dagster/app
COPY docker/dagster/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && python -m venv /opt/dbt-venv \
    && /opt/dbt-venv/bin/pip install --no-cache-dir 'dbt-core==1.10.15' 'dbt-postgres==1.10.2' \
    && mkdir -p "$DAGSTER_HOME"
COPY dagster_project ./dagster_project
