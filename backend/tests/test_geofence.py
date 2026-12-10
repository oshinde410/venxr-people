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
