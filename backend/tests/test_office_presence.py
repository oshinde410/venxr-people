"""Rectangle office geofences, native Wi-Fi access points and presence monitoring."""
import pytest

from app.models import AttendanceSession, OfficeNetwork, PresenceSample
from tests.conftest import OFFICE_LAT, OFFICE_LNG, auth, north_of_office

OFFICE_WIFI = {"ssid": "Venxr Office", "bssid": "10:22:33:44:55:66", "rssi": -55}
OTHER_WIFI = {"ssid": "Home Wi-Fi", "bssid": "20:22:33:44:55:66", "rssi": -48}


def pos(metres: float, accuracy: float = 12):
    lat, lng = north_of_office(metres)
    return {"latitude": lat, "longitude": lng, "accuracy_m": accuracy}


@pytest.fixture
def office_network(db, office):
    network = OfficeNetwork(
        office_id=office.id, ssid=OFFICE_WIFI["ssid"], bssid=OFFICE_WIFI["bssid"],
    )
    db.add(network)
    db.commit()
    return network


def check_in(client, user, position=None, wifi=None, headers=None):
    return client.post(
        "/api/attendance/check-in",
        headers=headers or auth(user),
        json={"position": position, "wifi": wifi, "location_consent": True},
    )


def presence(client, user, body, headers=None):
    return client.post(
        "/api/attendance/location-monitor/presence",
        headers=headers or auth(user),
        json=body,
    )


def background_sample(client, token, wifi):
    return client.post(
        "/api/attendance/location-monitor/background-wifi-sample",
        headers={"Authorization": f"Bearer {token}"},
        json={"position": None, "location_status": "UNAVAILABLE", "wifi": wifi},
    )


# ---------- Rectangle offices through the API ----------

def rectangle_corners(half_north_m: float, half_east_m: float):
    per_lng = 111_195.08 * 0.9482  # cos(18.52°)
    dlat, dlng = half_north_m / 111_195.08, half_east_m / per_lng
    return [[OFFICE_LAT + dlat, OFFICE_LNG - dlng], [OFFICE_LAT + dlat, OFFICE_LNG + dlng],
            [OFFICE_LAT - dlat, OFFICE_LNG + dlng], [OFFICE_LAT - dlat, OFFICE_LNG - dlng]]


def test_rectangle_office_controls_check_in(client, db, org, frozen):
    created = client.post("/api/offices", headers=auth(org["superadmin"]), json={
        "name": "Rect HQ", "geofence_type": "POLYGON",
        "boundary": rectangle_corners(30, 50), "boundary_buffer_m": 10,
    })
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["geofence_type"] == "POLYGON" and len(body["boundary"]) == 4
    assert abs(body["latitude"] - OFFICE_LAT) < 1e-6 and abs(body["longitude"] - OFFICE_LNG) < 1e-6

    outside = check_in(client, org["emp"], pos(45))
    assert outside.status_code == 403 and outside.json()["detail"]["code"] == "OUTSIDE_GEOFENCE"
    inside = check_in(client, org["emp"], pos(35))
    assert inside.status_code == 200, inside.text
    assert inside.json()["active_session"]["verified_by"] == "GPS"

    geofences = client.get("/api/offices/geofences", headers=auth(org["emp"])).json()
    assert geofences[0]["geofence_type"] == "POLYGON" and len(geofences[0]["boundary"]) == 4


def test_rectangle_office_validation(client, org):
    missing = client.post("/api/offices", headers=auth(org["superadmin"]),
                          json={"name": "Bad", "geofence_type": "POLYGON"})
    assert missing.status_code == 422
    flat = client.post("/api/offices", headers=auth(org["superadmin"]), json={
        "name": "Flat", "geofence_type": "POLYGON",
        "boundary": [[18.52, 73.85], [18.52, 73.851], [18.52, 73.852], [18.52, 73.853]],
    })
    assert flat.status_code == 422 and "line" in flat.text


# ---------- Office Wi-Fi access points ----------

def test_check_in_with_authorized_wifi_works_without_gps(client, office, office_network, org, frozen):
    response = check_in(client, org["emp"], wifi=OFFICE_WIFI)
    assert response.status_code == 200, response.text
    session = response.json()["active_session"]
    assert session["mode"] == "OFFICE" and session["office_name"] == "Pune HQ"
    assert session["verified_by"] == "WIFI"


def test_wifi_check_in_requires_matching_ssid_bssid_and_signal(client, office, office_network, org):
    weak = {**OFFICE_WIFI, "rssi": -75}
    response = check_in(client, org["emp"], wifi=weak)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "LOCATION_REQUIRED"

    wrong_ssid = {**OFFICE_WIFI, "ssid": "Nearby Network"}
    response = check_in(client, org["emp"], wifi=wrong_ssid)
    assert response.status_code == 400

    response = check_in(client, org["emp"], wifi=OTHER_WIFI)
    assert response.status_code == 400


def test_hr_can_manage_wifi_access_points_and_signal_threshold(client, office, org):
    hr = org["hr"]
    added = client.post(
        f"/api/offices/{office.id}/networks", headers=auth(hr),
        json={"ssid": "Venxr Office", "bssid": "10-22-33-44-55-66"},
    )
    assert added.status_code == 201, added.text
    assert added.json()["bssid"] == OFFICE_WIFI["bssid"]

    duplicate = client.post(
        f"/api/offices/{office.id}/networks", headers=auth(org["superadmin"]),
        json=OFFICE_WIFI,
    )
    assert duplicate.status_code == 409

    invalid = client.post(
        f"/api/offices/{office.id}/networks", headers=auth(hr),
        json={"ssid": "Venxr Office", "bssid": "02:00:00:00:00:00"},
    )
    assert invalid.status_code == 422

    threshold = client.put(
        f"/api/offices/{office.id}/wifi-settings", headers=auth(hr),
        json={"wifi_min_rssi": -60},
    )
    assert threshold.status_code == 200 and threshold.json()["wifi_min_rssi"] == -60
    assert check_in(client, org["emp"], wifi={**OFFICE_WIFI, "rssi": -65}).status_code == 400
    assert check_in(client, org["emp"], wifi={**OFFICE_WIFI, "rssi": -55}).status_code == 200

    office_list = client.get("/api/offices", headers=auth(hr)).json()
    assert office_list[0]["wifi_min_rssi"] == -60
    assert office_list[0]["networks"][0]["ssid"] == "Venxr Office"
    removed = client.delete(
        f"/api/offices/{office.id}/networks/{added.json()['id']}", headers=auth(hr),
    )
    assert removed.status_code == 200


def test_public_ip_headers_cannot_authorize_check_in(client, office_network, org):
    response = check_in(
        client, org["emp"], headers={**auth(org["emp"]), "True-Client-IP": "49.36.10.20"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "LOCATION_REQUIRED"


# ---------- Presence tracking and time outside ----------

def test_presence_needs_current_consent(client, db, office, org, frozen):
    assert check_in(client, org["emp"], pos(10)).status_code == 200
    org["emp"].location_monitoring_consent_at = frozen.now
    org["emp"].location_monitoring_consent_version = 2
    db.commit()

    status_res = client.get("/api/attendance/location-monitor/status", headers=auth(org["emp"])).json()
    assert status_res["active"] is True and status_res["presence_active"] is False
    assert status_res["presence_consent_required"] is True
    frozen.advance(minutes=5)
    assert presence(client, org["emp"], {"position": pos(10)}).status_code == 403

    me = client.post("/api/auth/location-monitoring-consent", headers=auth(org["emp"])).json()
    assert me["presence_tracking_consent"] is True
    status_res = client.get("/api/attendance/location-monitor/status", headers=auth(org["emp"])).json()
    assert status_res["presence_active"] is True and status_res["presence_interval_minutes"] == 5
    assert presence(client, org["emp"], {"position": pos(10)}).status_code == 200


def test_background_wifi_samples_are_session_scoped_and_privacy_minimized(
    client, db, office, office_network, org, frozen,
):
    emp = org["emp"]
    assert check_in(client, emp, pos(10)).status_code == 200
    no_consent = client.post("/api/attendance/location-monitor/background-token", headers=auth(emp))
    assert no_consent.status_code == 403

    client.post("/api/auth/location-monitoring-consent", headers=auth(emp))
    issued = client.post("/api/attendance/location-monitor/background-token", headers=auth(emp))
    assert issued.status_code == 200, issued.text
    token = issued.json()["access_token"]
    invalid_scope = client.get("/api/attendance/me/today", headers={"Authorization": f"Bearer {token}"})
    assert invalid_scope.status_code == 401

    frozen.advance(minutes=5)
    inside = background_sample(client, token, OFFICE_WIFI)
    assert inside.status_code == 200 and inside.json()["result"] == "INSIDE"
    assert inside.json()["source"] == "WIFI"

    frozen.advance(minutes=5)
    outside = background_sample(client, token, OTHER_WIFI)
    assert outside.status_code == 200 and outside.json()["result"] == "OUTSIDE"
    assert outside.json()["source"] == "WIFI"
    assert db.query(PresenceSample).count() == 2
    assert "bssid" not in str([(sample.result, sample.source) for sample in db.query(PresenceSample)])

    client.post("/api/attendance/check-out", headers=auth(emp), json={"location_status": "UNAVAILABLE"})
    frozen.advance(minutes=5)
    rejected = background_sample(client, token, OFFICE_WIFI)
    assert rejected.status_code == 409
    assert db.query(AttendanceSession).one().last_presence_at is not None


def test_time_outside_is_measured_from_gps_and_wifi_samples(client, db, office, office_network, org, frozen):
    emp = org["emp"]
    assert check_in(client, emp, pos(10)).status_code == 200
    client.post("/api/auth/location-monitoring-consent", headers=auth(emp))

    def sample(body):
        frozen.advance(minutes=5)
        response = presence(client, emp, body)
        assert response.status_code == 200, response.text
        return response.json()

    assert sample({"position": pos(10)})["result"] == "INSIDE"
    assert presence(client, emp, {"position": pos(10)}).status_code == 429
    left = sample({"position": pos(900)})
    assert left["result"] == "OUTSIDE" and left["presence"]["currently_outside"] is True
    assert sample({"position": pos(900)})["result"] == "OUTSIDE"
    back = sample({"position": pos(900), "wifi": OFFICE_WIFI})
    assert back["result"] == "INSIDE" and back["source"] == "WIFI"
    assert back["presence"]["outside_minutes"] == 10
    assert back["presence"]["currently_outside"] is False
    assert [(period["minutes"], period["ongoing"]) for period in back["presence"]["periods"]] == [(10, False)]
    assert sample({"position": pos(140, accuracy=100)})["result"] == "UNKNOWN"
    assert sample({"location_status": "UNAVAILABLE"})["result"] == "UNKNOWN"

    frozen.advance(minutes=60)
    today = client.get("/api/attendance/me/today", headers=auth(emp)).json()
    assert today["presence_tracking_enabled"] is True
    assert today["presence"]["outside_minutes"] == 10
    assert today["presence"]["untracked_minutes"] == 65
    assert db.query(PresenceSample).count() == 6
    assert "latitude" not in str([(sample.result, sample.source) for sample in db.query(PresenceSample)])

    team = client.get("/api/attendance/team", headers=auth(org["hr"])).json()
    row = next(item for item in team["rows"] if item["user"]["id"] == emp.id)
    assert row["outside_minutes"] == 10 and row["currently_outside"] is False
    history = client.get(f"/api/attendance/users/{emp.id}/history", headers=auth(org["lead"])).json()
    assert history[0]["outside_minutes"] == 10
    export = client.get("/api/attendance/export", headers=auth(org["hr"]))
    assert export.text.splitlines()[0].endswith("verified_by,outside_minutes")
    assert ",GPS,10" in export.text


def test_background_service_runs_scheduled_hr_alerts(client, office, org, frozen):
    emp = org["emp"]
    response = check_in(client, emp, pos(10))
    assert response.status_code == 200, response.text
    client.post("/api/auth/location-monitoring-consent", headers=auth(emp))
    token = client.post("/api/attendance/location-monitor/background-token", headers=auth(emp)).json()["access_token"]

    for expected in (1, 2, 3):
        frozen.advance(hours=2)
        response = background_sample(client, token, OTHER_WIFI)
        assert response.status_code == 200, response.text
        assert response.json()["result"] == "OUTSIDE"
        assert response.json()["consecutive_outside"] == expected
        assert response.json()["hr_notified"] is (expected == 3)


def test_scheduled_check_counts_authorized_wifi_as_inside(client, office_network, org, frozen):
    emp = org["emp"]
    check_in(client, emp, pos(10))
    client.post("/api/auth/location-monitoring-consent", headers=auth(emp))
    frozen.advance(hours=2)
    response = client.post(
        "/api/attendance/location-monitor/check",
        headers=auth(emp),
        json={"position": pos(900), "wifi": OFFICE_WIFI},
    )
    assert response.status_code == 200
    assert response.json()["result"] == "INSIDE" and response.json()["source"] == "WIFI"
    assert response.json()["consecutive_outside"] == 0
