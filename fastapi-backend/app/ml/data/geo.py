"""Bangalore geospatial helpers, zone definitions, and restaurant coordinate enrichment."""
import math
from dataclasses import dataclass

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

BENGALURU_REF_LAT = 12.95
BENGALURU_REF_LON = 77.64
KM_PER_DEG_LAT = 111.0
KM_PER_DEG_LON = 111.32 * math.cos(math.radians(BENGALURU_REF_LAT))


def latlon_to_bengaluru_km(coords: np.ndarray) -> np.ndarray:
    """
    Project WGS84 (lat, lon) coordinates into local Bengaluru tangent-plane kilometers:
      dy_km = (lat - 12.95) * 111.0
      dx_km = (lon - 77.64) * 111.32 * cos(radians(12.95))
    """
    arr = np.asarray(coords, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError(f"Expected shape (n, 2) for [lat, lon], got {arr.shape}")
    dy_km = (arr[:, 0] - BENGALURU_REF_LAT) * KM_PER_DEG_LAT
    dx_km = (arr[:, 1] - BENGALURU_REF_LON) * KM_PER_DEG_LON
    return np.column_stack([dy_km, dx_km])


def bengaluru_km_to_latlon(coords_km: np.ndarray) -> np.ndarray:
    """Exact inverse of `latlon_to_bengaluru_km`, returning (lat, lon)."""
    arr = np.asarray(coords_km, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError(f"Expected shape (n, 2) for [dy_km, dx_km], got {arr.shape}")
    lat = BENGALURU_REF_LAT + arr[:, 0] / KM_PER_DEG_LAT
    lon = BENGALURU_REF_LON + arr[:, 1] / KM_PER_DEG_LON
    return np.column_stack([lat, lon])


class BengaluruTangentPlaneProjector(BaseEstimator, TransformerMixin):
    """Deterministic sklearn transformer projecting (lat, lon) -> (dy_km, dx_km)."""

    def __init__(
        self,
        ref_lat: float = BENGALURU_REF_LAT,
        ref_lon: float = BENGALURU_REF_LON,
    ):
        self.ref_lat = ref_lat
        self.ref_lon = ref_lon

    def fit(self, X, y=None):
        self.km_per_deg_lat_ = 111.0
        self.km_per_deg_lon_ = 111.32 * math.cos(math.radians(self.ref_lat))
        return self

    def transform(self, X) -> np.ndarray:
        arr = np.asarray(X, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != 2:
            raise ValueError(f"Expected shape (n, 2) for [lat, lon], got {arr.shape}")
        dy_km = (arr[:, 0] - self.ref_lat) * self.km_per_deg_lat_
        dx_km = (arr[:, 1] - self.ref_lon) * self.km_per_deg_lon_
        return np.column_stack([dy_km, dx_km])

    def inverse_transform(self, X_km) -> np.ndarray:
        arr = np.asarray(X_km, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != 2:
            raise ValueError(f"Expected shape (n, 2) for [dy_km, dx_km], got {arr.shape}")
        lat = self.ref_lat + arr[:, 0] / self.km_per_deg_lat_
        lon = self.ref_lon + arr[:, 1] / self.km_per_deg_lon_
        return np.column_stack([lat, lon])


@dataclass(frozen=True)
class ZoneSpec:
    zone_id: str
    name: str
    lat: float
    lon: float
    radius_km: float
    lunch_weight: float
    dinner_weight: float
    traffic_base: float


# Realistic Bangalore delivery zones (matching backend/scripts/seed.js neighborhood coords)
BANGALORE_ZONES: tuple[ZoneSpec, ...] = (
    ZoneSpec("BLR_IND", "Indiranagar", 12.9784, 77.6408, 2.6, 1.35, 1.45, 1.15),
    ZoneSpec("BLR_KOR", "Koramangala", 12.9345, 77.6265, 2.8, 1.40, 1.65, 1.22),
    ZoneSpec("BLR_CBD", "MG Road / CBD", 12.9756, 77.6066, 2.4, 1.60, 1.10, 1.30),
    ZoneSpec("BLR_HSR", "HSR Layout", 12.9121, 77.6446, 2.7, 1.15, 1.55, 1.14),
    ZoneSpec("BLR_BLD", "Bellandur", 12.9279, 77.6762, 3.0, 1.45, 1.35, 1.28),
    ZoneSpec("BLR_JAY", "Jayanagar", 12.9250, 77.5938, 2.6, 1.05, 1.25, 1.08),
    ZoneSpec("BLR_WHT", "Whitefield", 12.9698, 77.7499, 3.3, 1.30, 1.35, 1.24),
    ZoneSpec("BLR_MAL", "Malleswaram", 13.0035, 77.5709, 2.5, 0.95, 1.15, 1.06),
)

ZONE_BY_ID: dict[str, ZoneSpec] = {z.zone_id: z for z in BANGALORE_ZONES}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle Haversine distance in kilometers between two WGS84 points."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def haversine_km_vec(lat1, lon1, lat2, lon2):
    """Vectorized Haversine distance in km for NumPy arrays / Pandas Series."""
    r = 6371.0
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = (
        np.sin(dphi / 2.0) ** 2
        + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * np.arcsin(np.clip(np.sqrt(a), 0.0, 1.0))


def nearest_zone(lat: float, lon: float) -> ZoneSpec:
    """Return the closest Bangalore zone centroid for a coordinate pair."""
    return min(BANGALORE_ZONES, key=lambda z: haversine_km(lat, lon, z.lat, z.lon))


def assign_restaurant_coordinates(restaurants: list[dict], seed: int = 42) -> list[dict]:
    """
    Deterministically enrich seeded restaurants missing latitude/longitude with
    realistic Bangalore zone coordinates while preserving any existing coordinates.
    """
    rng = np.random.default_rng(seed)
    enriched = []
    for idx, rest in enumerate(restaurants):
        copy = dict(rest)
        if copy.get("latitude") is not None and copy.get("longitude") is not None:
            lat = float(copy["latitude"])
            lon = float(copy["longitude"])
            zone = nearest_zone(lat, lon)
        else:
            zone = BANGALORE_ZONES[idx % len(BANGALORE_ZONES)]
            # ~1 deg lat ~= 111 km, ~1 deg lon ~= 108 km at Bangalore latitude
            angle = rng.uniform(0.0, 2.0 * math.pi)
            dist_km = rng.uniform(0.15, min(1.4, zone.radius_km * 0.55))
            lat = round(zone.lat + (dist_km * math.sin(angle)) / 111.0, 6)
            lon = round(zone.lon + (dist_km * math.cos(angle)) / 108.0, 6)
            copy["latitude"] = lat
            copy["longitude"] = lon

        copy.setdefault("zone_id", zone.zone_id)
        copy.setdefault("address", f"{10 + (idx * 7) % 180} Main Road, {zone.name}, Bengaluru")
        enriched.append(copy)
    return enriched
