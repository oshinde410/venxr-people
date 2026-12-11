"""In-app office presence: classify samples and measure time spent outside the office.

A PWA can only sample while it is open and visible, so the timeline has gaps. Each known state
(the verified check-in, then every sample) is trusted for at most `max_gap` afterwards; time
beyond that is reported as "not tracked" instead of being guessed as inside or outside.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import AttendanceMode, SessionStatus
from app.models import AttendanceSession, PresenceSample, User
from app.services.geofence import GeofenceResult, evaluate_geofence

CONSENT_VERSION = 3               # monitoring consent text that covers Android background Wi-Fi checks
MIN_TRUSTED_GAP = timedelta(minutes=15)


def has_presence_consent(user: User) -> bool:
    return (user.location_monitoring_consent_at is not None
            and (user.location_monitoring_consent_version or 0) >= CONSENT_VERSION)


def max_gap(interval_minutes: int) -> timedelta:
    return max(MIN_TRUSTED_GAP, timedelta(minutes=3 * interval_minutes))


@dataclass
class Classification:
    result: str                  # INSIDE | OUTSIDE | UNKNOWN
    source: str                  # GPS | WIFI | NONE
    geofence: GeofenceResult | None = None


def classify(position, offices, max_accuracy_m: float, wifi_office, wifi_observed: bool = False) -> Classification:
    """A verified office AP or GPS can establish presence; an observed non-office AP counts as outside.

    "Clear" means the person is further outside than the GPS accuracy radius, so a fuzzy fix at
    the edge of the office is UNKNOWN rather than OUTSIDE. Missing or redacted Wi-Fi data is
    UNKNOWN, not evidence that the employee left.
    """
    geofence = None
    if position is not None:
        geofence = evaluate_geofence(position.latitude, position.longitude, position.accuracy_m,
                                     offices, max_accuracy_m)
    if wifi_office is not None:
        return Classification("INSIDE", "WIFI", geofence)
    if geofence is not None and geofence.inside:
        return Classification("INSIDE", "GPS", geofence)
    if geofence is not None and geofence.reason == "OUTSIDE_GEOFENCE":
        margin = position.accuracy_m or 0
        if geofence.outside_by_m is not None and geofence.outside_by_m > margin:
            return Classification("OUTSIDE", "GPS", geofence)
    if wifi_observed:
        return Classification("OUTSIDE", "WIFI", geofence)
    return Classification("UNKNOWN", "NONE", geofence)


@dataclass
class OutsidePeriod:
    start: datetime
    end: datetime
    minutes: int
    ongoing: bool


@dataclass
class PresenceSummary:
    tracked: bool = False                    # at least one sample was taken
    outside_minutes: int = 0
    untracked_minutes: int = 0
    currently_outside: bool = False
    last_sample_at: datetime | None = None
    last_result: str | None = None
    periods: list[OutsidePeriod] = field(default_factory=list)


def _minutes(delta: timedelta) -> int:
    return max(0, int(delta.total_seconds() // 60))


def summarize_session(session: AttendanceSession, samples: list[PresenceSample], now: datetime,
                      interval_minutes: int, summary: PresenceSummary | None = None) -> PresenceSummary:
    """Add one office session's presence timeline to `summary`."""
    summary = summary or PresenceSummary()
    if session.mode != AttendanceMode.OFFICE or session.status == SessionStatus.MISSED_CHECKOUT:
        return summary
    end = session.check_out_at or now
    gap = max_gap(interval_minutes)
    # The check-in itself was verified inside the office.
    points = [(session.check_in_at, "INSIDE")]
    points += [(s.sampled_at, s.result) for s in samples if session.check_in_at <= s.sampled_at <= end]
    points.sort(key=lambda point: point[0])
    if len(points) > 1:
        summary.tracked = True
        summary.last_sample_at, summary.last_result = points[-1]

    open_start: datetime | None = None
    open_end: datetime | None = None

    def close_period(ongoing: bool = False):
        nonlocal open_start, open_end
        if open_start is not None and open_end is not None and open_end > open_start:
            summary.periods.append(OutsidePeriod(open_start, open_end, _minutes(open_end - open_start), ongoing))
        open_start = open_end = None

    for index, (at, state) in enumerate(points):
        segment_end = points[index + 1][0] if index + 1 < len(points) else end
        if segment_end <= at:
            continue
        known_until = min(segment_end, at + gap)
        if state == "OUTSIDE":
            summary.outside_minutes += _minutes(known_until - at)
            if open_start is None:
                open_start = at
            open_end = known_until
        else:
            if state == "UNKNOWN":
                summary.untracked_minutes += _minutes(segment_end - at)
                close_period()
                continue
            close_period()
        summary.untracked_minutes += _minutes(segment_end - known_until)
        if known_until < segment_end:
            close_period()

    still_open = session.check_out_at is None and points[-1][1] == "OUTSIDE" and now - points[-1][0] <= gap
    if still_open:
        summary.currently_outside = True
        open_end = now
    close_period(ongoing=still_open)
    return summary


def _samples_by_session(db: Session, sessions: list[AttendanceSession]) -> dict[int, list[PresenceSample]]:
    ids = [s.id for s in sessions if s.mode == AttendanceMode.OFFICE]
    grouped: dict[int, list[PresenceSample]] = {}
    if ids:
        for sample in db.scalars(
            select(PresenceSample).where(PresenceSample.session_id.in_(ids)).order_by(PresenceSample.sampled_at)
        ):
            grouped.setdefault(sample.session_id, []).append(sample)
    return grouped


def summarize_sessions(db: Session, sessions: list[AttendanceSession], now: datetime,
                       interval_minutes: int) -> dict[int, PresenceSummary]:
    """Presence summary per user, combining all their given sessions (one query for all samples)."""
    samples = _samples_by_session(db, sessions)
    result: dict[int, PresenceSummary] = {}
    for session in sorted(sessions, key=lambda s: s.check_in_at):
        if session.mode != AttendanceMode.OFFICE:
            continue
        result[session.user_id] = summarize_session(
            session, samples.get(session.id, []), now, interval_minutes, result.get(session.user_id),
        )
    return result


def summarize_each(db: Session, sessions: list[AttendanceSession], now: datetime,
                   interval_minutes: int) -> dict[int, PresenceSummary]:
    """Presence summary per session id (one query for all samples)."""
    samples = _samples_by_session(db, sessions)
    return {
        session.id: summarize_session(session, samples.get(session.id, []), now, interval_minutes)
        for session in sessions if session.mode == AttendanceMode.OFFICE
    }
