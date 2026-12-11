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
    """An office geofence: a circle (centre + radius) or, when `boundary` is set, a polygon.

    For a polygon the centre is only used for display; containment is decided by the
    boundary corners plus `buffer_m`, a tolerance band for indoor GPS drift.
    """

    id: int
    name: str
    latitude: float
    longitude: float
    radius_m: int
    boundary: tuple[tuple[float, float], ...] | None = None
    buffer_m: float = 0


MIN_BOUNDARY_AREA_M2 = 25
MAX_BOUNDARY_SPAN_M = 5000


def _local_xy(lat: float, lng: float, lat0: float, lng0: float) -> tuple[float, float]:
    """Project to metres on a plane tangent at (lat0, lng0). Accurate to centimetres at building scale."""
    scale = math.pi / 180 * EARTH_RADIUS_M
    return (lng - lng0) * scale * math.cos(math.radians(lat0)), (lat - lat0) * scale


def _segment_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def polygon_distance_m(lat: float, lng: float, boundary) -> tuple[bool, float]:
    """(inside, metres to the nearest edge). The edge itself counts as inside."""
    corners = [_local_xy(c_lat, c_lng, lat, lng) for c_lat, c_lng in boundary]
    inside = False
    edge_distance = math.inf
    for index, (ax, ay) in enumerate(corners):
        bx, by = corners[(index + 1) % len(corners)]
        edge_distance = min(edge_distance, _segment_distance(0.0, 0.0, ax, ay, bx, by))
        if (ay > 0) != (by > 0) and 0 < (bx - ax) * (0 - ay) / (by - ay) + ax:
            inside = not inside
    return inside or edge_distance < 1e-6, edge_distance


def normalize_boundary(points) -> tuple[list[tuple[float, float]], float, float]:
    """Validate 4 corners and order them around their centre.

    Corners may be entered in any order; sorting by angle around the centroid always gives a
    simple (non-crossing) outline for a rectangle or any convex four-sided shape.
    Returns (ordered corners, centre latitude, centre longitude). Raises ValueError.
    """
    corners = [(float(lat), float(lng)) for lat, lng in points]
    if len(corners) != 4:
        raise ValueError("Enter exactly 4 corner points")
    if not all(is_valid_coordinate(lat, lng) for lat, lng in corners):
        raise ValueError("Every corner needs a valid latitude (-90 to 90) and longitude (-180 to 180)")
    centre_lat = sum(lat for lat, _ in corners) / 4
    centre_lng = sum(lng for _, lng in corners) / 4
    xy = [_local_xy(lat, lng, centre_lat, centre_lng) for lat, lng in corners]
    order = sorted(range(4), key=lambda i: math.atan2(xy[i][1], xy[i][0]))
    corners = [corners[i] for i in order]
    xy = [xy[i] for i in order]
    for i in range(4):
        for j in range(i + 1, 4):
            span = math.hypot(xy[i][0] - xy[j][0], xy[i][1] - xy[j][1])
            if span < 1:
                raise ValueError("Two corners are at the same place; each corner must be a different point")
            if span > MAX_BOUNDARY_SPAN_M:
                raise ValueError("The office area is too large; corners must be within 5 km of each other")
    area = abs(sum(xy[i][0] * xy[(i + 1) % 4][1] - xy[(i + 1) % 4][0] * xy[i][1] for i in range(4))) / 2
    if area < MIN_BOUNDARY_AREA_M2:
        raise ValueError("The corners are almost in a line; they must enclose an area of at least 25 m²")
    return corners, centre_lat, centre_lng


@dataclass(frozen=True)
class GeofenceResult:
    inside: bool
    reason: str               # machine-readable code
    message: str              # human-readable explanation
    office: OfficePoint | None = None   # matched office, or nearest one if outside
    # Circle: metres from the centre. Polygon: metres from the nearest edge (0 when inside).
    distance_m: float | None = None
    outside_by_m: float | None = None   # how far beyond the allowed area (<= 0 when inside)


def office_containment(lat: float, lng: float, office: OfficePoint) -> tuple[bool, float, float]:
    """(inside, distance_m, outside_by_m) for one office geofence."""
    if office.boundary:
        in_polygon, edge = polygon_distance_m(lat, lng, office.boundary)
        outside_by = -edge if in_polygon else edge - office.buffer_m
        return outside_by <= 0, 0.0 if in_polygon else edge, outside_by
    distance = haversine_m(lat, lng, office.latitude, office.longitude)
    return distance <= office.radius_m, distance, distance - office.radius_m


def evaluate_geofence(
    lat: float, lng: float, accuracy_m: float | None,
    offices: list[OfficePoint], max_accuracy_m: float,
) -> GeofenceResult:
    """Decide whether a reported position is inside any active office geofence.

    Rules (deliberately strict, so attendance can be trusted):
      * coordinates must be valid;
      * the GPS fix must be at least as precise as `max_accuracy_m`;
      * circle: the distance to the office centre must be <= the office radius;
        polygon: the point must be inside the corners or within the buffer band around them
        (the boundary counts as inside in both cases).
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

    nearest, nearest_distance, nearest_outside_by = None, math.inf, math.inf
    for office in offices:
        inside, distance, outside_by = office_containment(lat, lng, office)
        if inside:
            return GeofenceResult(True, "INSIDE", f"You are inside {office.name}.", office, distance, outside_by)
        if outside_by < nearest_outside_by:
            nearest, nearest_distance, nearest_outside_by = office, distance, outside_by

    return GeofenceResult(
        False, "OUTSIDE_GEOFENCE",
        f"You are about {_human_distance(nearest_outside_by)} outside {nearest.name}. "
        "Check-in is only allowed inside the office unless you have approved WFH today.",
        nearest, nearest_distance, nearest_outside_by,
    )


def _human_distance(metres: float) -> str:
    metres = max(metres, 0)
    return f"{metres / 1000:.1f} km" if metres >= 1000 else f"{round(metres)} m"
