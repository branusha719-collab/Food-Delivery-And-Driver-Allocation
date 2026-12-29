"""
Current weather for the delivery zones, from Open-Meteo (free, no key).

Only the fixed zone centres are sent, never anything about a customer or an order.
An answer is kept for 10 minutes. If the service is slow or down, orders carry on with
DEFAULT, which is marked "assumed" so nobody mistakes it for a measurement.
"""
import logging
import time
from concurrent.futures import ThreadPoolExecutor, wait
from threading import Lock

import httpx

from app.ml.data.geo import BANGALORE_ZONES

logger = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
KEEP_SEC = 600          # how long an answer is used
RETRY_SEC = 60          # after a failure, wait this long before asking again
ORDER_WAIT_SEC = 0.3    # the longest an order waits for the weather
ESTIMATE_WAIT_SEC = 1.5 # the estimate on the checkout page can wait longer: nothing depends on it

DEFAULT = {"weatherCondition": "CLEAR", "rainIntensity": 0.0, "source": "assumed"}

# WMO weather code -> (the model's category, rain intensity 0..1 in the range it was trained on)
CLEAR, CLOUDY, LIGHT, HEAVY = "CLEAR", "CLOUDY", "LIGHT_RAIN", "HEAVY_RAIN"
WMO_CODES = {
    0: (CLEAR, 0.0), 1: (CLEAR, 0.0), 2: (CLOUDY, 0.0), 3: (CLOUDY, 0.0),
    45: (CLOUDY, 0.0), 48: (CLOUDY, 0.0),                               # fog
    51: (LIGHT, 0.2), 53: (LIGHT, 0.25), 55: (LIGHT, 0.3),              # drizzle
    61: (LIGHT, 0.35), 63: (LIGHT, 0.6), 65: (HEAVY, 0.85),             # rain
    80: (LIGHT, 0.4), 81: (LIGHT, 0.6), 82: (HEAVY, 1.0),               # showers
    95: (HEAVY, 0.8), 96: (HEAVY, 0.9), 99: (HEAVY, 1.0),               # thunderstorm
}

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="weather")
_lock = Lock()
_job = None
_saved = (0.0, {})      # (good until, {zone id: weather})


def _fetch() -> dict:
    """One request for all zones."""
    response = httpx.get(URL, timeout=4, params={
        "latitude": ",".join(str(z.lat) for z in BANGALORE_ZONES),
        "longitude": ",".join(str(z.lon) for z in BANGALORE_ZONES),
        "current": "weather_code",
    })
    response.raise_for_status()
    zones = {}
    for zone, place in zip(BANGALORE_ZONES, response.json(), strict=True):
        condition, rain = WMO_CODES[place["current"]["weather_code"]]
        zones[zone.zone_id] = {"weatherCondition": condition, "rainIntensity": rain,
                               "source": "measured"}
    return zones


def _refresh():
    global _saved
    try:
        _saved = (time.monotonic() + KEEP_SEC, _fetch())
    except Exception as error:
        logger.warning("Weather unavailable, using the default: %r", error)
        _saved = (time.monotonic() + RETRY_SEC, {})


def refresh_if_old():
    """Ask again in the background if the saved weather is too old. Returns at once."""
    global _job
    with _lock:
        if time.monotonic() >= _saved[0] and (_job is None or _job.done()):
            _job = _worker.submit(_refresh)
        return _job


def current(zone_id: str, wait_sec: float = ORDER_WAIT_SEC) -> dict:
    """The weather in a zone now. Never raises, and never takes longer than `wait_sec`."""
    job = refresh_if_old()
    if job:
        wait([job], timeout=wait_sec)
    good_until, zones = _saved
    return dict(zones.get(zone_id, DEFAULT) if time.monotonic() < good_until else DEFAULT)


def reset():
    """Forget the saved weather (for tests)."""
    global _job, _saved
    _job, _saved = None, (0.0, {})
