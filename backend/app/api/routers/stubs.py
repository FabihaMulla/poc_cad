"""Non-POC controllers (API_SPECIFICATION §9): UsageController, PlatformController, ReviewController, notes.
Reads return real or seeded data; writes return 501 not_in_poc."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.session import get_db
from ...domain.models import MaterialRule, ToothTemplate, User
from ...services import metering_service
from ..deps import current_user, lab_admin, lab_user, platform_admin

router = APIRouter(tags=["not in POC"])
NOT_IN_POC = "This feature is not part of the POC."

PLANS = [  # sample values from the prototype (S8); no real payment
    {"name": "Starter", "monthly_limit": 50, "current": True},
    {"name": "Professional", "monthly_limit": 200, "current": False},
    {"name": "Enterprise", "monthly_limit": None, "current": False},
]


def not_in_poc():
    raise HTTPException(501, NOT_IN_POC)


@router.get("/usage", tags=["usage"])
def get_usage(db: Session = Depends(get_db), user: User = Depends(lab_user)):
    u = metering_service.usage(db, user.lab_id)
    return u | {"plans": [p | {"current": p["name"] == u["plan"]} for p in PLANS]}


@router.post("/usage/plan", tags=["usage"])
def change_plan(_: User = Depends(lab_admin)):
    not_in_poc()


@router.get("/platform/material-rules", tags=["platform"])
def material_rules(db: Session = Depends(get_db), _: User = Depends(platform_admin)):
    return [{"rule_id": str(r.rule_id), "material": r.material, "min_thickness": r.min_thickness,
             "cement_gap": None, "contact_tolerance": None, "source": "datasheet (placeholder)"}
            for r in db.scalars(select(MaterialRule).order_by(MaterialRule.material))]


@router.get("/platform/templates", tags=["platform"])
def templates(db: Session = Depends(get_db), _: User = Depends(platform_admin)):
    return [{"template_id": str(t.template_id), "fdi": t.fdi, "mesh_key": t.mesh_key}
            for t in db.scalars(select(ToothTemplate).order_by(ToothTemplate.fdi))]


@router.put("/platform/material-rules", tags=["platform"])
def save_material_rule(_: User = Depends(platform_admin)):
    not_in_poc()


@router.post("/platform/templates", tags=["platform"])
def save_template(_: User = Depends(platform_admin)):
    not_in_poc()


@router.post("/platform/labs", tags=["platform"])
def create_lab(_: User = Depends(platform_admin)):
    not_in_poc()


@router.get("/review/{token}", tags=["review"])
def review_case(token: str, db: Session = Depends(get_db)):
    """Seeded read for the S11 prototype: token 'demo' shows the demo lab's newest case. No share links in the
    POC (D2 deferred), so every other token is 404."""
    from ...domain.models import Case, Lab
    from ...scripts.seed import DEMO_LAB
    case = None
    if token == "demo":
        case = db.scalar(select(Case).join(Lab, Lab.lab_id == Case.lab_id).where(Lab.name == DEMO_LAB)
                         .order_by(Case.created_at.desc()).limit(1))
    if case is None:
        raise HTTPException(404, "This review link is not valid.")
    return {"case_id": str(case.case_id), "case_number": case.case_number, "target_fdi": case.target_fdi,
            "status": "pending", "comments": [], "note": "Dentist link is not part of the POC (sample data)."}


@router.post("/review/{token}/approve", tags=["review"])
def review_approve(token: str):
    not_in_poc()


@router.post("/review/{token}/comments", tags=["review"])
def review_comment(token: str):
    not_in_poc()


@router.post("/cases/{case_id}/notes", tags=["cases"])
def add_note(case_id: str, _: User = Depends(current_user)):
    not_in_poc()
