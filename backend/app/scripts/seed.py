"""Seed data (DATABASE_DESIGN.md §6). Idempotent: does nothing if the demo lab exists.

Run: python -m app.scripts.seed    (after `alembic upgrade head`)
Sample people and passwords are for local development only; they come from the prototype screens.
"""
import os
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.session import session_factory
from ..domain.models import Lab, MaterialRule, Plan, Subscription, User
from ..services.passwords import hash_password

DEMO_LAB = "Demo Dental Lab"
DEMO_PASSWORD = os.environ.get("SEED_PASSWORD", "demo1234")
USERS = [  # (display_name, email, role)
    ("Sam Lee", "tech@demo.lab", "lab_technician"),
    ("Alex Kim", "admin@demo.lab", "lab_admin"),
    ("Jordan Park", "platform@demo.lab", "platform_admin"),
]
RULES = [("zirconia", 0.50), ("metal", 0.30), ("pfm", 0.50)]  # mm, "datasheet (placeholder)"


def seed(s: Session) -> bool:
    if s.scalar(select(Lab).where(Lab.name == DEMO_LAB)):
        return False
    lab = Lab(name=DEMO_LAB, status="active")
    plan = Plan(name="Starter", monthly_limit=50, price_usd=0.0)
    s.add_all([lab, plan])
    s.flush()
    s.add(Subscription(lab_id=lab.lab_id, plan_id=plan.plan_id, status="active",
                       renews_on=date.today() + timedelta(days=30)))
    pw = hash_password(DEMO_PASSWORD)
    for name, email, role in USERS:
        s.add(User(lab_id=lab.lab_id, email=email, password_hash=pw, role=role, active=True, display_name=name))
    for material, t in RULES:
        s.add(MaterialRule(material=material, min_thickness=t))
    s.commit()
    return True


if __name__ == "__main__":
    with session_factory()() as s:
        print("seeded" if seed(s) else "already seeded")
