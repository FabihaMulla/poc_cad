"""Entity layer (ARCH.png): SQLAlchemy models for the 15 ERD tables (ALL_erd.png).

Table and column names follow the ERD exactly (migration 0001). Columns added by migration 0002
(approved additions A1-A4, DATABASE_DESIGN.md §4) are marked `# A1` ... `# A4`.
Python class names follow the class diagram (e.g. `Case` maps to `dental_case`).
"""
from .base import Base
from .tenancy import Lab, Plan, Subscription, UsageRecord
from .users import AuditEntry, Notification, User
from .cases import Case, Design, ExportFile, Job, Scan, ToothRegion
from .platform import MaterialRule, ToothTemplate

__all__ = ["Base", "Lab", "Plan", "Subscription", "UsageRecord", "User", "AuditEntry", "Notification",
           "Case", "Scan", "Job", "ToothRegion", "Design", "ExportFile", "ToothTemplate", "MaterialRule"]
