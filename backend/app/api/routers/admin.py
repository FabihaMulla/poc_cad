"""AdminController: lab users and roles (minimal real), audit log (real, read-only)."""
from datetime import date, datetime, time, timedelta, UTC

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...db.session import get_db
from ...domain.models import AuditEntry, Case, User
from ...services import audit_service
from ...services.passwords import hash_password
from ..deps import _uuid, lab_admin
from .auth import user_view

router = APIRouter(prefix="/admin", tags=["admin"])
ASSIGNABLE = ("lab_technician", "lab_admin")


class NewUser(BaseModel):
    email: str
    display_name: str
    role: str = "lab_technician"
    password: str


class RolePatch(BaseModel):
    role: str


@router.get("/users")
def list_users(db: Session = Depends(get_db), admin: User = Depends(lab_admin)):
    q = select(User).where(User.lab_id == admin.lab_id, User.active.is_(True)).order_by(User.display_name)
    return [user_view(u) | {"is_self": u.user_id == admin.user_id} for u in db.scalars(q)]


@router.post("/users", status_code=201)
def create_user(body: NewUser, db: Session = Depends(get_db), admin: User = Depends(lab_admin)):
    if body.role not in ASSIGNABLE:
        raise HTTPException(422, "Role must be Technician or Lab Admin.")
    if "@" not in body.email or len(body.password) < 8:
        raise HTTPException(422, "Enter an e-mail address and a password of at least 8 characters.")
    u = User(lab_id=admin.lab_id, email=body.email.strip().lower(), display_name=body.display_name.strip(),
             role=body.role, active=True, password_hash=hash_password(body.password))
    db.add(u)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A user with this e-mail already exists.")
    audit_service.record(db, lab_id=admin.lab_id, user=admin, entity_type="user", entity_id=u.user_id,
                         action=f"User {u.display_name or u.email} added as {_role_label(u.role)}")
    db.commit()
    return user_view(u)


def _own_user(db: Session, admin: User, user_id: str) -> User:
    u = db.get(User, _uuid(user_id))
    if not u or u.lab_id != admin.lab_id or not u.active:
        raise HTTPException(404, "User not found.")
    return u


def _role_label(role: str) -> str:
    return {"lab_technician": "Technician", "lab_admin": "Lab Admin"}.get(role, role)


@router.patch("/users/{user_id}")
def assign_role(user_id: str, body: RolePatch, db: Session = Depends(get_db), admin: User = Depends(lab_admin)):
    u = _own_user(db, admin, user_id)
    if body.role not in ASSIGNABLE:
        raise HTTPException(422, "Role must be Technician or Lab Admin.")
    if u.user_id == admin.user_id and body.role != "lab_admin":
        raise HTTPException(409, "You cannot remove your own admin role.")
    if u.role != body.role:
        u.role = body.role
        audit_service.record(db, lab_id=admin.lab_id, user=admin, entity_type="user", entity_id=u.user_id,
                             action=f"Role of {u.display_name or u.email} changed to {_role_label(u.role)}")
        db.commit()
    return user_view(u)


@router.delete("/users/{user_id}", status_code=204)
def deactivate(user_id: str, db: Session = Depends(get_db), admin: User = Depends(lab_admin)):
    u = _own_user(db, admin, user_id)
    if u.user_id == admin.user_id:
        raise HTTPException(409, "You cannot remove yourself.")
    u.active = False
    audit_service.record(db, lab_id=admin.lab_id, user=admin, entity_type="user", entity_id=u.user_id,
                         action=f"User {u.display_name or u.email} removed")
    db.commit()


@router.get("/audit")
def list_audit(case_id: str | None = None, user_id: str | None = None, day: date | None = None,
               limit: int = 100, db: Session = Depends(get_db), admin: User = Depends(lab_admin)):
    q = (select(AuditEntry, Case.case_number, User.display_name)
         .outerjoin(Case, AuditEntry.case_id == Case.case_id).outerjoin(User, AuditEntry.user_id == User.user_id)
         .where(AuditEntry.lab_id == admin.lab_id))
    if case_id:
        q = q.where(AuditEntry.case_id == _uuid(case_id))
    if user_id:
        q = q.where(AuditEntry.user_id == _uuid(user_id))
    if day:
        start = datetime.combine(day, time.min, tzinfo=UTC)
        q = q.where(AuditEntry.at >= start, AuditEntry.at < start + timedelta(days=1))
    q = q.order_by(AuditEntry.at.desc(), AuditEntry.audit_id.desc()).limit(min(limit, 500))
    return [{"audit_id": str(a.audit_id), "at": a.at, "case_id": str(a.case_id) if a.case_id else None,
             "case_number": num, "actor": name or a.actor_label or "System",
             "user_id": str(a.user_id) if a.user_id else None, "action": a.action, "entity_type": a.entity_type}
            for a, num, name in db.execute(q)]


@router.get("/audit/filters")
def audit_filters(db: Session = Depends(get_db), admin: User = Depends(lab_admin)):
    cases = db.execute(select(Case.case_id, Case.case_number).where(Case.lab_id == admin.lab_id)
                       .order_by(Case.case_number.desc())).all()
    users = db.execute(select(User.user_id, User.display_name).where(User.lab_id == admin.lab_id)
                       .order_by(User.display_name)).all()
    return {"cases": [{"case_id": str(c), "case_number": n} for c, n in cases],
            "users": [{"user_id": str(u), "display_name": d} for u, d in users]}
