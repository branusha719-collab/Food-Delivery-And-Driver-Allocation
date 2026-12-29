"""Run the ETL on records built by the Node backend's real code.

Skipped unless Node.js is installed and `npm ci` has been run in backend/.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import extract, quality
from pipeline.run import find_mongo_url, process

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"


@pytest.fixture(scope="module")
def node_raw(tmp_path_factory):
    if not shutil.which("node") or not (BACKEND / "node_modules" / "mongoose").exists():
        pytest.skip("needs Node.js and `npm ci` in backend/")
    out = tmp_path_factory.mktemp("node") / "docs.json"
    subprocess.run(["node", str(HERE / "node_documents.js"), str(BACKEND), str(out)],
                   check=True, capture_output=True, timeout=120)
    body = json.loads(out.read_text(encoding="utf-8"))
    return {name: [extract.scrub(name, d) for d in body.get(name, [])]
            for name in extract.COLLECTIONS}


def test_node_data_is_understood(node_raw):
    tables, summary, rejected = process(node_raw)
    errors = {r["rule"] for r in summary["rules"] if r["severity"] == "error"}
    assert errors == {"ORD015"} and len(rejected) == 1

    order = tables["fact_orders"].iloc[0]
    assert order["total_amount_minor"] == 2 * 34900 + 4000
    assert order["delivery_minutes"] == 40

    menu = tables["dim_menu_items"].set_index("name")
    assert menu.loc["Biryani", "price_minor"] == 34900      # not multiplied again
    assert tables["dim_restaurants"]["menu_item_count"].tolist() == [1, 1]
    drivers = tables["dim_users"]
    assert drivers.loc[drivers["user_id"] == "driver-1", "vehicle_type"].item() == "BIKE"


def test_node_statuses_are_known():
    source = BACKEND / "src" / "utils" / "orderStatus.js"
    if not source.exists() or not shutil.which("node"):
        pytest.skip("needs Node.js and backend/")
    script = f"console.log(JSON.stringify(require({json.dumps(str(source))}).ALL_ORDER_STATUSES))"
    out = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
    assert set(json.loads(out.stdout)) <= quality.STATUSES


def test_finds_either_backend_address(tmp_path):
    root = tmp_path / "data-engineering"
    for folder in (root, tmp_path / "backend", tmp_path / "fastapi-backend"):
        folder.mkdir()
    (tmp_path / "backend" / ".env").write_text("MONGODB_URI=mongodb://a:1/food_delivery\n")
    assert find_mongo_url(root, {})[:2] == ("mongodb://a:1/food_delivery", None)

    (tmp_path / "fastapi-backend" / ".env").write_text("MONGODB_URL=mongodb://a:1\n")
    assert find_mongo_url(root, {})[1] == "food_delivery"   # same server: no conflict

    (tmp_path / "fastapi-backend" / ".env").write_text("MONGODB_URL=mongodb://other:1\n")
    with pytest.raises(ValueError):
        find_mongo_url(root, {})
