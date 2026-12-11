"""Validated Wi-Fi evidence and access-point administration inputs."""
import re

from pydantic import BaseModel, Field, field_validator


_BSSID = re.compile(r"^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$")
_REDACTED_BSSIDS = {"00:00:00:00:00:00", "02:00:00:00:00:00"}


def normalize_bssid(value: str) -> str:
    normalized = value.strip().replace("-", ":").lower()
    if not _BSSID.fullmatch(normalized) or normalized in _REDACTED_BSSIDS:
        raise ValueError("Enter a real Wi-Fi BSSID in the format 10:23:45:67:89:ab")
    if int(normalized[:2], 16) & 1:
        raise ValueError("A Wi-Fi BSSID must be a unicast hardware address")
    return normalized


def validate_ssid(value: str) -> str:
    if not value or len(value.encode("utf-8")) > 32:
        raise ValueError("SSID must contain between 1 and 32 UTF-8 bytes")
    return value


class WifiAccessPointIn(BaseModel):
    ssid: str = Field(min_length=1, max_length=32)
    bssid: str = Field(min_length=17, max_length=17)

    @field_validator("ssid")
    @classmethod
    def valid_ssid(cls, value: str) -> str:
        return validate_ssid(value)

    @field_validator("bssid")
    @classmethod
    def valid_bssid(cls, value: str) -> str:
        return normalize_bssid(value)


class WifiEvidenceIn(WifiAccessPointIn):
    rssi: int = Field(ge=-100, le=0, description="Received signal strength in dBm")
