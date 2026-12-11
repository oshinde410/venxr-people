"""Server-side matching of native Wi-Fi observations to HR-authorized access points."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Office, OfficeNetwork
from app.schemas.network import WifiEvidenceIn


def matching_office(db: Session, wifi: WifiEvidenceIn | None) -> Office | None:
    """Find an active office only when SSID, BSSID, and its minimum RSSI all match."""
    if wifi is None:
        return None
    networks = db.scalars(
        select(OfficeNetwork).join(Office, Office.id == OfficeNetwork.office_id)
        .where(
            Office.is_active.is_(True),
            OfficeNetwork.ssid == wifi.ssid,
            OfficeNetwork.bssid == wifi.bssid,
        ).order_by(OfficeNetwork.id)
    )
    for network in networks:
        if wifi.rssi >= network.office.wifi_min_rssi:
            return network.office
    return None
