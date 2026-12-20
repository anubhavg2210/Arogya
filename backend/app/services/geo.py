"""Geospatial helpers using approximate straight-line Haversine distance."""

from __future__ import annotations

import math

from app.exceptions import InvalidParametersError

EARTH_RADIUS_KM = 6371.0


def haversine_distance_km(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:
    """Return approximate straight-line (Haversine) distance in kilometers.

    This is great-circle straight-line distance, NOT driving or road distance.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lng2 - lng1)

    sin_half_phi = math.sin(delta_phi / 2.0)
    sin_half_lambda = math.sin(delta_lambda / 2.0)

    a = (
        sin_half_phi * sin_half_phi
        + math.cos(phi1) * math.cos(phi2) * sin_half_lambda * sin_half_lambda
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(EARTH_RADIUS_KM * c, 2)


def validate_location_params(
    *,
    lat: float | None,
    lng: float | None,
    max_distance_km: float | None,
) -> tuple[float, float] | None:
    """Validate optional coordinate query parameters without defaulting location.

    Returns ``(lat, lng)`` if both are provided, or ``None`` if neither is provided.
    Raises ``InvalidParametersError`` for partial coordinates or distance without coords.
    """
    has_lat = lat is not None
    has_lng = lng is not None

    if has_lat != has_lng:
        raise InvalidParametersError(
            code="invalid_location_params",
            message="Both 'lat' and 'lng' must be provided together.",
            details={"lat_provided": has_lat, "lng_provided": has_lng},
        )

    if max_distance_km is not None and not (has_lat and has_lng):
        raise InvalidParametersError(
            code="invalid_location_params",
            message="Both 'lat' and 'lng' are required when 'max_distance_km' is supplied.",
            details={"max_distance_km": max_distance_km},
        )

    if not has_lat:
        return None

    assert lat is not None and lng is not None
    return (lat, lng)
