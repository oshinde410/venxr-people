"""Geofence maths. Pure functions, no database access — easy to test and reason about."""
import math
from dataclasses import dataclass

EARTH_RADIUS_M = 6_371_008.8  # mean Earth radius (IUGG)


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres between two WGS-84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(min(1.0, a)))


def is_valid_coordinate(lat: float, lng: float) -> bool:
    return (
        isinstance(lat, (int, float)) and isinstance(lng, (int, float))
        and math.isfinite(lat) and math.isfinite(lng)
        and -90 <= lat <= 90 and -180 <= lng <= 180
    )


@dataclass(frozen=True)
class OfficePoint:
    id: int
    name: str
    latitude: float
    longitude: float
    radius_m: int


@dataclass(frozen=True)
class GeofenceResult:
    inside: bool
    reason: str               # machine-readable code
    message: str              # human-readable explanation
    office: OfficePoint | None = None   # matched office, or nearest one if outside
    distance_m: float | None = None


def evaluate_geofence(
    lat: float, lng: float, accuracy_m: float | None,
    offices: list[OfficePoint], max_accuracy_m: float,
) -> GeofenceResult:
    """Decide whether a reported position is inside any active office geofence.

    Rules (deliberately strict, so attendance can be trusted):
      * coordinates must be valid;
      * the GPS fix must be at least as precise as `max_accuracy_m`;
      * the distance to the office centre must be <= the office radius (boundary counts as inside).
    """
    if not is_valid_coordinate(lat, lng):
        return GeofenceResult(False, "INVALID_COORDINATES", "The location received is not a valid GPS position.")
    if not offices:
        return GeofenceResult(False, "NO_OFFICE_CONFIGURED", "No office location has been configured yet. Contact your admin.")
    if accuracy_m is not None and (not math.isfinite(accuracy_m) or accuracy_m < 0):
        return GeofenceResult(False, "INVALID_COORDINATES", "The GPS accuracy value is invalid.")
    if accuracy_m is not None and accuracy_m > max_accuracy_m:
        return GeofenceResult(
            False, "LOW_ACCURACY",
            f"Your GPS fix is too imprecise (±{round(accuracy_m)} m; at most ±{round(max_accuracy_m)} m is accepted). "
            "Turn on precise location, move near a window and try again.",
        )

    nearest, nearest_distance = None, math.inf
    for office in offices:
        distance = haversine_m(lat, lng, office.latitude, office.longitude)
        if distance < nearest_distance:
            nearest, nearest_distance = office, distance
        if distance <= office.radius_m:
            return GeofenceResult(True, "INSIDE", f"You are inside {office.name}.", office, distance)

    return GeofenceResult(
        False, "OUTSIDE_GEOFENCE",
        f"You are about {_human_distance(nearest_distance - nearest.radius_m)} outside {nearest.name}. "
        "Check-in is only allowed inside the office unless you have approved WFH today.",
        nearest, nearest_distance,
    )


def _human_distance(metres: float) -> str:
    metres = max(metres, 0)
    return f"{metres / 1000:.1f} km" if metres >= 1000 else f"{round(metres)} m"
