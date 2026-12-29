"""Print everything the pipeline reads from MongoDB as one JSON document.

    python -m pipeline.snapshot > snapshot.json      (needs MONGODB_URL)
"""
import json
import sys

from pipeline import extract
from pipeline.run import find_mongo_url


def main() -> None:
    url, database, _ = find_mongo_url()
    if not url:
        sys.exit("Set MONGODB_URL first")
    json.dump(extract.from_mongo(url, database), sys.stdout)


if __name__ == "__main__":
    main()
