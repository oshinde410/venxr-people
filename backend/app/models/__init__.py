"""Import every model so SQLAlchemy metadata (and Alembic) sees all tables."""
from app.models.attendance import AttendanceSession, LocationCheck, PresenceSample, RegularisationRequest
from app.models.core import (
    AuditLog, CompanySettings, Department, Holiday, MilestoneEmail, Notification, Office, OfficeNetwork, Organization,
    StoredFile, User,
)
from app.models.expenses import ExpenseClaim
from app.models.performance import Appraisal, AppraisalCycle, Goal, GoalUpdate
from app.models.policies import PolicyAcknowledgement, PolicyDocument, PolicyVersion
from app.models.recognition import Badge, BadgeAward
from app.models.requests import LeaveBalance, LeaveRequest, LeaveType, WfhDate, WfhRequest

__all__ = [
    "Appraisal", "AppraisalCycle", "AttendanceSession", "AuditLog", "Badge", "BadgeAward",
    "CompanySettings", "Department", "ExpenseClaim", "Goal", "GoalUpdate", "Holiday",
    "LeaveBalance", "LeaveRequest", "LeaveType", "LocationCheck", "MilestoneEmail", "Notification", "Office", "OfficeNetwork", "PresenceSample",
    "PolicyAcknowledgement", "PolicyDocument", "PolicyVersion", "RegularisationRequest",
    "Organization", "StoredFile", "User", "WfhDate", "WfhRequest",
]
