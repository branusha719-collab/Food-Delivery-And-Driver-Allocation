"""AWS Lambda triggers.

export_snapshot  runs on a timer: MongoDB -> s3://<bucket>/raw/<time>.json
process_upload   runs when a file lands in raw/: quality checks + clean tables
                 -> s3://<bucket>/processed/<name>/

Output never goes under raw/, so the trigger cannot call itself forever.
"""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote_plus

from pipeline import extract, load, quality, transform


def _s3():
    import boto3  # provided by the Lambda runtime
    return boto3.client("s3")


def export_snapshot(event, context, s3=None, raw=None):
    s3 = s3 or _s3()
    raw = raw or extract.from_mongo(os.environ["MONGODB_URL"])
    key = f"raw/{datetime.now(timezone.utc):%Y-%m-%dT%H-%M-%SZ}.json"
    s3.put_object(Bucket=os.environ["DATA_BUCKET"], Key=key,
                  Body=json.dumps(raw).encode("utf-8"), ContentType="application/json")
    return {"written": key}


def process_upload(event, context, s3=None):
    s3 = s3 or _s3()
    results = []
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])
        if not (key.startswith("raw/") and key.endswith(".json")):
            continue

        body = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
        raw = {name: [extract.scrub(name, d) for d in body.get(name, [])]
               for name in extract.COLLECTIONS}
        report = quality.run_checks(raw)
        tables = transform.build_tables(raw, report)
        summary = report.summary(raw)
        rejected = [{"order": raw["orders"][i]} for i in sorted(report.rejected["orders"])]

        prefix = f"processed/{Path(key).stem}"
        with tempfile.TemporaryDirectory() as tmp:  # /tmp is the only writable folder
            out = load.save(tables, summary, rejected, tmp)
            for path in sorted(out.rglob("*")):
                if path.is_file():
                    s3.put_object(Bucket=bucket,
                                  Key=f"{prefix}/{path.relative_to(out).as_posix()}",
                                  Body=path.read_bytes())

        # These lines show up in CloudWatch Logs.
        print(json.dumps({"file": key, "errors": summary["errors"],
                          "warnings": summary["warnings"],
                          "rejected": summary["rows_rejected"]}))
        results.append({"file": key, "output": prefix, "errors": summary["errors"]})
    return {"processed": results}
