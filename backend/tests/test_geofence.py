"""Pure geofence maths — no database involved."""
import math

from app.services.geofence import OfficePoint, evaluate_geofence, haversine_m, is_valid_coordinate
from tests.conftest import OFFICE_LAT, OFFICE_LNG, north_of_office

OFFICE = OfficePoint(1, "Pune HQ", OFFICE_LAT, OFFICE_LNG, 100)


def test_haversine_zero_distance():
    assert haversine_m(OFFICE_LAT, OFFICE_LNG, OFFICE_LAT, OFFICE_LNG) == 0


def test_haversine_known_distance_pune_to_mumbai():
    # Pune (18.5204, 73.8567) to Mumbai CST (18.9400, 72.8355) is about 117 km.
    d = haversine_m(18.5204, 73.8567, 18.9400, 72.8355)
    assert 115_000 < d < 120_000


def test_haversine_small_offset_is_accurate():
    lat, lng = north_of_office(50)
    assert abs(haversine_m(OFFICE_LAT, OFFICE_LNG, lat, lng) - 50) < 0.5


def test_inside_geofence():
    lat, lng = north_of_office(60)
    result = evaluate_geofence(lat, lng, 15, [OFFICE], 150)
    assert result.inside and result.reason == "INSIDE" and result.office.id == 1


def test_outside_geofence():
    lat, lng = north_of_office(400)
    result = evaluate_geofence(lat, lng, 15, [OFFICE], 150)
    assert not result.inside and result.reason == "OUTSIDE_GEOFENCE"
    assert 390 < result.distance_m < 410
    assert "300 m outside" in result.message


def test_boundary_counts_as_inside():
    lat, lng = north_of_office(100)
    exact = haversine_m(lat, lng, OFFICE_LAT, OFFICE_LNG)
    office = OfficePoint(1, "Edge", OFFICE_LAT, OFFICE_LNG, math.ceil(exact))
    assert evaluate_geofence(lat, lng, 10, [office], 150).inside
    just_outside_lat, _ = north_of_office(101)
    assert not evaluate_geofence(just_outside_lat, lng, 10, [OFFICE], 150).inside


def test_low_accuracy_rejected():
    lat, lng = north_of_office(10)
    result = evaluate_geofence(lat, lng, 500, [OFFICE], 150)
    assert not result.inside and result.reason == "LOW_ACCURACY"


def test_invalid_coordinates():
    assert not is_valid_coordinate(91, 0)
    assert not is_valid_coordinate(0, 181)
    assert not is_valid_coordinate(float("nan"), 0)
    assert evaluate_geofence(95, 0, 10, [OFFICE], 150).reason == "INVALID_COORDINATES"


def test_no_office_configured():
    assert evaluate_geofence(OFFICE_LAT, OFFICE_LNG, 10, [], 150).reason == "NO_OFFICE_CONFIGURED"


def test_multiple_offices_picks_matching_one():
    far = OfficePoint(2, "Mumbai", 18.94, 72.8355, 200)
    lat, lng = north_of_office(20)
    result = evaluate_geofence(lat, lng, 10, [far, OFFICE], 150)
    assert result.inside and result.office.name == "Pune HQ"


# ---------- 4-corner (rectangle) geofences ----------

from app.services.geofence import normalize_boundary, polygon_distance_m  # noqa: E402

METRES_PER_DEGREE_LNG = 111_195.08 * math.cos(math.radians(OFFICE_LAT))


def offset(north_m: float, east_m: float) -> tuple[float, float]:
    return OFFICE_LAT + north_m / 111_195.08, OFFICE_LNG + east_m / METRES_PER_DEGREE_LNG


# A 100 m (east-west) x 60 m (north-south) rectangle centred on the office.
RECTANGLE = (offset(30, -50), offset(30, 50), offset(-30, 50), offset(-30, -50))
RECT_OFFICE = OfficePoint(2, "Rect HQ", OFFICE_LAT, OFFICE_LNG, 100, RECTANGLE, 10)


def test_point_inside_rectangle():
    lat, lng = offset(20, 45)
    result = evaluate_geofence(lat, lng, 10, [RECT_OFFICE], 150)
    assert result.inside and result.distance_m == 0


def test_point_in_buffer_band_counts_as_inside():
    lat, lng = offset(38, 0)          # 8 m north of the 30 m edge, buffer is 10 m
    result = evaluate_geofence(lat, lng, 10, [RECT_OFFICE], 150)
    assert result.inside and 7.5 < result.distance_m < 8.5


def test_point_outside_rectangle_reports_distance_beyond_buffer():
    lat, lng = offset(0, 150)         # 100 m east of the 50 m edge
    result = evaluate_geofence(lat, lng, 10, [RECT_OFFICE], 150)
    assert not result.inside and result.reason == "OUTSIDE_GEOFENCE"
    assert 99 < result.distance_m < 101 and 89 < result.outside_by_m < 91
    assert "90 m outside Rect HQ" in result.message


def test_rectangle_is_not_a_circle():
    # 45 m north is inside a 100 m circle but outside a 60 m-tall rectangle (+10 m buffer).
    lat, lng = offset(45, 0)
    assert evaluate_geofence(lat, lng, 10, [OFFICE], 150).inside
    assert not evaluate_geofence(lat, lng, 10, [RECT_OFFICE], 150).inside


def test_polygon_edge_counts_as_inside():
    inside, distance = polygon_distance_m(*offset(30, 0), RECTANGLE)
    assert inside and distance < 0.01


def test_corners_in_any_order_are_reordered_into_a_simple_outline():
    crossed = [RECTANGLE[0], RECTANGLE[2], RECTANGLE[1], RECTANGLE[3]]   # a "bow-tie" order
    corners, centre_lat, centre_lng = normalize_boundary(crossed)
    assert abs(centre_lat - OFFICE_LAT) < 1e-9 and abs(centre_lng - OFFICE_LNG) < 1e-9
    office = OfficePoint(3, "Reordered", centre_lat, centre_lng, 100, tuple(corners), 0)
    assert evaluate_geofence(*offset(0, 0), 10, [office], 150).inside
    assert evaluate_geofence(*offset(25, 45), 10, [office], 150).inside


def test_invalid_corner_sets_are_rejected():
    import pytest

    with pytest.raises(ValueError, match="exactly 4"):
        normalize_boundary(RECTANGLE[:3])
    with pytest.raises(ValueError, match="almost in a line"):
        normalize_boundary([offset(0, 0), offset(0, 10), offset(0, 20), offset(0.01, 30)])
    with pytest.raises(ValueError, match="same place"):
        normalize_boundary([offset(0, 0), offset(0, 0), offset(30, 30), offset(0, 30)])
    with pytest.raises(ValueError, match="too large"):
        normalize_boundary([offset(0, 0), offset(0, 6000), offset(30, 6000), offset(30, 0)])
