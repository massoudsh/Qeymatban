"""Geospatial features derived from coordinates and points of interest.

Location is the strongest predictor of property value, so it has to enter the
model as data rather than only as a text label. Distances are computed against a
POI reference table; when coordinates are missing every function returns ``None``
so callers can impute explicitly and lower confidence instead of guessing.
"""

from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0088

# Kinds that matter for residential pricing, with the radius used for density.
DENSITY_RADIUS_KM = 1.5
POI_KINDS = ("metro", "arterial", "park", "school", "hospital", "mall")

LOCATION_FEATURES = (
    "metro_distance_km",
    "arterial_distance_km",
    "park_distance_km",
    "poi_density",
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(h))


def _nearest_distance(latitude: float, longitude: float, pois, kinds: tuple[str, ...]) -> float | None:
    distances = [
        haversine_km(latitude, longitude, poi["latitude"], poi["longitude"])
        for poi in pois
        if poi["kind"] in kinds
    ]
    return min(distances) if distances else None


def location_features(latitude: float | None, longitude: float | None, pois: list[dict]) -> dict[str, float | None]:
    """Distance to the nearest metro/arterial/park plus POI density.

    ``pois`` holds dicts with ``kind``, ``latitude`` and ``longitude``. Any
    feature with no supporting POI is ``None``, not zero: zero would claim the
    property sits on top of a metro station.
    """
    if latitude is None or longitude is None:
        return dict.fromkeys(LOCATION_FEATURES)

    within_radius = sum(
        1
        for poi in pois
        if haversine_km(latitude, longitude, poi["latitude"], poi["longitude"]) <= DENSITY_RADIUS_KM
    )

    return {
        "metro_distance_km": _nearest_distance(latitude, longitude, pois, ("metro",)),
        "arterial_distance_km": _nearest_distance(latitude, longitude, pois, ("arterial",)),
        "park_distance_km": _nearest_distance(latitude, longitude, pois, ("park",)),
        "poi_density": float(within_radius) if pois else None,
    }
