#!/bin/bash
# Runs on the server. Sends a database snapshot to S3, where the arriving file starts the
# Lambda that checks and cleans it. Then refreshes the PostgreSQL tables.
set -euo pipefail
export PATH=$PATH:/snap/bin HOME=/root
region=${1:-ap-south-1}
cd "$(dirname "$0")/../.."
bucket="food-delivery-data-$(aws sts get-caller-identity --query Account --output text)-$region"
file=$(mktemp)
trap 'rm -f "$file"' EXIT
docker compose run --rm -T etl python -m pipeline.snapshot > "$file"
aws s3 cp "$file" "s3://$bucket/raw/$(date -u +%Y-%m-%dT%H-%M-%SZ).json" --only-show-errors
docker compose run --rm -T etl
