"""Organization-owned public sign-in branding."""
from app.models import Organization, StoredFile
from tests.conftest import auth


def test_admin_branding_upload_is_public_only_for_the_configured_tenant(client, db, org):
    image = b"\xff\xd8\xff" + b"test-image-bytes"
    response = client.post(
        "/api/settings/branding/logo",
        headers=auth(org["hr"]),
        files={"file": ("company.jpg", image, "image/jpeg")},
    )
    assert response.status_code == 200, response.text
    logo_url = response.json()["logo_url"]
    assert logo_url and "/venxr-test/logo?" in logo_url

    public = client.get("/api/branding", params={"email_domain": "VENXR-TEST.COM"})
    assert public.status_code == 200
    assert public.json()["company_name"] == "Venxr Test"
    assert public.json()["logo_url"] == logo_url
    asset = client.get(logo_url)
    assert asset.status_code == 200 and asset.content == image
    assert asset.headers["x-content-type-options"] == "nosniff"

    other_org = Organization(
        name="Other Company", slug="other-company", email_domain="other-company.test", is_active=True,
    )
    db.add(other_org)
    db.commit()
    other_branding = client.get("/api/branding", params={"email_domain": "other-company.test"})
    assert other_branding.status_code == 200
    assert other_branding.json()["logo_url"] is None

    denied = client.post(
        "/api/settings/branding/login-background",
        headers=auth(org["emp"]),
        files={"file": ("company.jpg", image, "image/jpeg")},
    )
    assert denied.status_code == 403


def test_branding_upload_validates_image_and_remove_clears_the_asset(client, db, org):
    invalid = client.post(
        "/api/settings/branding/logo",
        headers=auth(org["hr"]),
        files={"file": ("fake.png", b"not an image", "image/png")},
    )
    assert invalid.status_code == 400
    assert db.query(StoredFile).count() == 0

    uploaded = client.post(
        "/api/settings/branding/login-background",
        headers=auth(org["superadmin"]),
        files={"file": ("background.png", b"\x89PNG\r\n\x1a\ncontent", "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    asset_url = uploaded.json()["login_background_url"]
    removed = client.delete("/api/settings/branding/login-background", headers=auth(org["hr"]))
    assert removed.status_code == 200 and removed.json()["login_background_url"] is None
    assert client.get(asset_url).status_code == 404
    assert db.query(StoredFile).count() == 0


def test_venanalytics_domain_uses_venxr_public_branding(client, db):
    venxr = Organization(name="Venxr", slug="venxr", email_domain="venxr.tech", is_active=True)
    db.add(venxr)
    db.commit()

    response = client.get("/api/branding", params={"email_domain": "VENANALYTICS.IO"})

    assert response.status_code == 200
    assert response.json()["company_name"] == "Venxr"
