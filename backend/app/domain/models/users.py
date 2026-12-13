"""app_user, audit_entry, notification."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import ROLES, Base, in_list, ts_now, uuid_pk


class User(Base):
    __tablename__ = "app_user"
    __table_args__ = (CheckConstraint(in_list("role", ROLES), name="role"),)
    user_id: Mapped[uuid.UUID] = uuid_pk()
    lab_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lab.lab_id"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")  # A1

    lab = relationship("Lab", back_populates="users")

    def check_password(self, password: str) -> bool:
        from ...services.passwords import verify_password
        return verify_password(password, self.password_hash)


class AuditEntry(Base):
    """Append-only. user_id is nullable after migration 0002 (A2) for System / dentist-link actors."""
    __tablename__ = "audit_entry"
    audit_id: Mapped[uuid.UUID] = uuid_pk()
    lab_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lab.lab_id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.user_id"), index=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = ts_now()
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dental_case.case_id"), index=True)  # A2
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # A2
    actor_label: Mapped[str | None] = mapped_column(Text)  # A2

    user = relationship("User")


Index("ix_audit_entry_lab_at", AuditEntry.lab_id, AuditEntry.at.desc())


class Notification(Base):
    __tablename__ = "notification"
    notification_id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.user_id"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
