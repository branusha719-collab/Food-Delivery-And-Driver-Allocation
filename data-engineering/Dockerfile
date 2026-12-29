# The ETL as a one-shot job: read MongoDB, check, load PostgreSQL, exit.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /etl

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pipeline ./pipeline
RUN useradd --system --no-create-home etl
USER etl

# The Parquet, CSV and report files stay in the container. PostgreSQL is what is kept.
CMD ["python", "-m", "pipeline.run", "--source", "mongo", "--postgres", "--out", "/tmp/output"]
