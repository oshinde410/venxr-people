import pytest
from pydantic import ValidationError

from app.schemas.admin import OfficeIn


BOUNDARY = [
    (18.5207, 73.8562),
    (18.5207, 73.8572),
    (18.5201, 73.8572),
    (18.5201, 73.8562),
]


def test_polygon_office_computes_its_display_centre():
    office = OfficeIn(name="Pune HQ", geofence_type="POLYGON", boundary=BOUNDARY)

    assert office.latitude == pytest.approx(18.5204)
    assert office.longitude == pytest.approx(73.8567)
    assert len(office.boundary) == 4


def test_polygon_office_rejects_missing_or_invalid_corners():
    with pytest.raises(ValidationError, match="4 corner points"):
        OfficeIn(name="Pune HQ", geofence_type="POLYGON")

    with pytest.raises(ValidationError, match="exactly 4"):
        OfficeIn(name="Pune HQ", geofence_type="POLYGON", boundary=BOUNDARY[:3])


def test_existing_circle_office_payloads_remain_valid():
    office = OfficeIn(name="Pune HQ", latitude=18.5204, longitude=73.8567, radius_m=100)

    assert office.geofence_type == "CIRCLE"
    assert office.boundary is None
