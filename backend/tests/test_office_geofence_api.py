from tests.conftest import OFFICE_LAT, OFFICE_LNG, auth


def test_super_admin_can_create_and_publish_four_corner_geofence(client, org):
    corners = [
        [OFFICE_LAT + 0.0003, OFFICE_LNG - 0.0005],
        [OFFICE_LAT + 0.0003, OFFICE_LNG + 0.0005],
        [OFFICE_LAT - 0.0003, OFFICE_LNG + 0.0005],
        [OFFICE_LAT - 0.0003, OFFICE_LNG - 0.0005],
    ]
    created = client.post("/api/offices", headers=auth(org["superadmin"]), json={
        "name": "Pune Rectangle",
        "geofence_type": "POLYGON",
        "boundary": corners,
        "boundary_buffer_m": 15,
    })

    assert created.status_code == 201, created.text
    office = created.json()
    assert office["geofence_type"] == "POLYGON"
    assert len(office["boundary"]) == 4
    assert office["boundary_buffer_m"] == 15
    assert office["latitude"] == OFFICE_LAT
    assert office["longitude"] == OFFICE_LNG

    visible = client.get("/api/offices/geofences", headers=auth(org["emp"]))
    assert visible.status_code == 200
    assert visible.json()[0]["boundary"] == office["boundary"]
