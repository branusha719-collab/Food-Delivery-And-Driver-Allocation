"""The sample menus: what they may contain, and that the models can use every kitchen."""
import json
import re

import pytest

from app.ml.data.synthetic_generator import model_cuisine
from app.ml.inference import VALID_CUISINES
from app.scripts.seed_restaurants import DATA_PATH

RESTAURANTS = json.loads(DATA_PATH.read_text(encoding="utf-8"))
MEAT = re.compile(r"chicken|lamb|duck|prawn|shrimp|fish|salmon|cod\b|tuna", re.I)


@pytest.mark.parametrize("restaurant", RESTAURANTS, ids=lambda r: r["name"])
def test_sample_menu(restaurant):
    text = json.dumps(restaurant).lower()
    assert not re.search(r"beef|pork|bacon|\bham\b|chorizo|steak|oink|wagyu", text)
    assert model_cuisine(restaurant["categories"]) in VALID_CUISINES
    assert len({d["id"] for d in restaurant["menu"]}) == len(restaurant["menu"])
    for dish in restaurant["menu"]:
        assert dish["dietary"] in ("Veg", "Egg", "Non-Veg")
        if dish["dietary"] != "Non-Veg":
            assert not MEAT.search(f"{dish['name']} {dish['description']}"), dish["name"]
