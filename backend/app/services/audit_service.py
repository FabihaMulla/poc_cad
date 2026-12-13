"""AuditService.record: append-only audit trail (API_SPECIFICATION §10).

`action` holds the text shown in the audit log (e.g. "Target tooth override → 36"); `entity_type` the kind of
object. There is no update or delete path anywhere in the code."""
from sqlalchemy.orm import Session

from ..domain.models import AuditEntry, User

SYSTEM = "System"


def record(db: Session, *, lab_id, action: str, entity_type: str, user: User | None = None, case_id=None,
           entity_id=None, actor_label: str | None = None) -> AuditEntry:
    e = AuditEntry(lab_id=lab_id, user_id=user.user_id if user else None, action=action, entity_type=entity_type,
                   case_id=case_id, entity_id=entity_id,
                   actor_label=actor_label if actor_label is not None else (None if user else SYSTEM))
    db.add(e)
    return e
