"""Try both Lambda functions on your laptop. No AWS account needed.

    python lambdas/local_test.py

A folder (output/fake_s3) pretends to be the S3 bucket.
"""
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "lambdas")]

import handler  # noqa: E402
from pipeline import extract  # noqa: E402


class FakeS3:
    def __init__(self, folder):
        self.folder = Path(folder)

    def put_object(self, Bucket, Key, Body, **_):
        path = self.folder / Bucket / Key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Body)

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO((self.folder / Bucket / Key).read_bytes())}


if __name__ == "__main__":
    s3 = FakeS3(ROOT / "output" / "fake_s3")
    os.environ["DATA_BUCKET"] = "demo-bucket"
    raw = extract.from_folder(ROOT / "sample" / "raw")
    written = handler.export_snapshot({}, None, s3=s3, raw=raw)["written"]
    print("1) export_snapshot wrote", written)
    event = {"Records": [{"s3": {"bucket": {"name": "demo-bucket"}, "object": {"key": written}}}]}
    print("2) process_upload returned", handler.process_upload(event, None, s3=s3))
