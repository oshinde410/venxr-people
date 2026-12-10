"""Import every model so SQLAlchemy metadata (and Alembic) sees all tables."""
from app.models.attendance import AttendanceSession, RegularisationRequest
from app.models.core import (
    AuditLog, CompanySettings, Department, Holiday, Notification, Office, StoredFile, User,
)
from app.models.expenses import ExpenseClaim
from app.models.performance import Appraisal, AppraisalCycle, Goal, GoalUpdate
from app.models.policies import PolicyAcknowledgement, PolicyDocument, PolicyVersion
from app.models.recognition import Badge, BadgeAward
from app.models.requests import LeaveBalance, LeaveRequest, LeaveType, WfhDate, WfhRequest

__all__ = [
    "Appraisal", "AppraisalCycle", "AttendanceSession", "AuditLog", "Badge", "BadgeAward",
    "CompanySettings", "Department", "ExpenseClaim", "Goal", "GoalUpdate", "Holiday",
    "LeaveBalance", "LeaveRequest", "LeaveType", "Notification", "Office",
    "PolicyAcknowledgement", "PolicyDocument", "PolicyVersion", "RegularisationRequest",
    "StoredFile", "User", "WfhDate", "WfhRequest",
]
