"""Enumerations shared by models, schemas and business logic."""
from enum import StrEnum


class Role(StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    HR_ADMIN = "HR_ADMIN"
    MANAGER = "MANAGER"
    EMPLOYEE = "EMPLOYEE"


ADMIN_ROLES = {Role.SUPER_ADMIN, Role.HR_ADMIN}


class AttendanceMode(StrEnum):
    OFFICE = "OFFICE"
    WFH = "WFH"


class SessionStatus(StrEnum):
    ACTIVE = "ACTIVE"              # checked in, not yet checked out
    COMPLETED = "COMPLETED"        # checked out normally (or regularised)
    MISSED_CHECKOUT = "MISSED_CHECKOUT"  # day ended without check-out; counts 0 until regularised


class ClosedBy(StrEnum):
    USER = "USER"
    AUTO_GEOFENCE = "AUTO_GEOFENCE"
    REGULARISATION = "REGULARISATION"
    ADMIN = "ADMIN"


class CheckoutLocationStatus(StrEnum):
    CAPTURED = "CAPTURED"
    DENIED = "DENIED"
    UNAVAILABLE = "UNAVAILABLE"


class RequestStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class HalfDaySession(StrEnum):
    FIRST_HALF = "FIRST_HALF"
    SECOND_HALF = "SECOND_HALF"


class ExpenseStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    PAID = "PAID"
    REJECTED = "REJECTED"


class BadgeAwardStatus(StrEnum):
    NOMINATED = "NOMINATED"   # peer nomination awaiting manager/admin approval
    AWARDED = "AWARDED"
    REJECTED = "REJECTED"


class CycleStatus(StrEnum):
    DRAFT = "DRAFT"
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class AppraisalStatus(StrEnum):
    PENDING_SELF = "PENDING_SELF"
    PENDING_MANAGER = "PENDING_MANAGER"
    COMPLETED = "COMPLETED"


class GoalStatus(StrEnum):
    PROPOSED = "PROPOSED"   # created, waiting for the other party to agree
    AGREED = "AGREED"
    COMPLETED = "COMPLETED"
    DROPPED = "DROPPED"
