"""Phase 2: migrations create exactly the ERD (0001) and the approved additions (0002)."""
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from .conftest import TEST_DB, alembic_cfg, requires_db

pytestmark = requires_db

# Transcribed by hand from ALL_erd.png: table -> [(column, ERD type)]
ERD = {
    "plan": [("plan_id", "uuid"), ("name", "text"), ("monthly_limit", "int"), ("price_usd", "float")],
    "lab": [("lab_id", "uuid"), ("name", "text"), ("status", "text"), ("created_at", "ts")],
    "subscription": [("subscription_id", "uuid"), ("lab_id", "uuid"), ("plan_id", "uuid"), ("status", "text"),
                     ("renews_on", "date")],
    "app_user": [("user_id", "uuid"), ("lab_id", "uuid"), ("email", "text"), ("password_hash", "text"),
                 ("role", "text"), ("active", "bool")],
    "audit_entry": [("audit_id", "uuid"), ("lab_id", "uuid"), ("user_id", "uuid"), ("action", "text"),
                    ("entity_type", "text"), ("at", "ts")],
    "notification": [("notification_id", "uuid"), ("user_id", "uuid"), ("text", "text"), ("read_at", "ts")],
    "dental_case": [("case_id", "uuid"), ("lab_id", "uuid"), ("created_by", "uuid"), ("target_fdi", "int"),
                    ("restoration", "text"), ("material", "text"), ("shade", "text"), ("status", "text"),
                    ("created_at", "ts")],
    "usage_record": [("usage_id", "uuid"), ("lab_id", "uuid"), ("case_id", "uuid"), ("recorded_at", "ts")],
    "scan": [("scan_id", "uuid"), ("case_id", "uuid"), ("file_key", "text"), ("format", "text"), ("jaw", "text"),
             ("size_bytes", "int")],
    "job": [("job_id", "uuid"), ("case_id", "uuid"), ("type", "text"), ("status", "text"),
            ("model_version", "text"), ("started_at", "ts"), ("finished_at", "ts"), ("error", "text")],
    "tooth_region": [("region_id", "uuid"), ("job_id", "uuid"), ("fdi", "int"), ("face_count", "int"),
                     ("confidence", "float")],
    "design": [("design_id", "uuid"), ("case_id", "uuid"), ("parent_id", "uuid"), ("version", "int"),
               ("mesh_key", "text"), ("margin_key", "text"), ("status", "text"), ("created_at", "ts")],
    "export_file": [("export_id", "uuid"), ("design_id", "uuid"), ("stl_key", "text"), ("metadata_key", "text"),
                    ("created_at", "ts")],
    "tooth_template": [("template_id", "uuid"), ("fdi", "int"), ("mesh_key", "text")],
    "material_rule": [("rule_id", "uuid"), ("material", "text"), ("min_thickness", "float")],
}
ERD_FKS = {("subscription", "lab_id", "lab"), ("subscription", "plan_id", "plan"), ("app_user", "lab_id", "lab"),
           ("audit_entry", "lab_id", "lab"), ("audit_entry", "user_id", "app_user"),
           ("notification", "user_id", "app_user"), ("dental_case", "lab_id", "lab"),
           ("dental_case", "created_by", "app_user"), ("usage_record", "lab_id", "lab"),
           ("usage_record", "case_id", "dental_case"), ("scan", "case_id", "dental_case"),
           ("job", "case_id", "dental_case"), ("tooth_region", "job_id", "job"),
           ("design", "case_id", "dental_case"), ("design", "parent_id", "design"),
           ("export_file", "design_id", "design")}
ADDITIONS = {"app_user": [("display_name", "text")],
             "audit_entry": [("case_id", "uuid"), ("entity_id", "uuid"), ("actor_label", "text")],
             "dental_case": [("case_number", "int")], "scan": [("original_name", "text")]}
PG = {"uuid": "UUID", "text": "TEXT", "int": "INTEGER", "float": "DOUBLE PRECISION", "bool": "BOOLEAN",
      "ts": "TIMESTAMP", "date": "DATE"}


def _schema():
    insp = inspect(create_engine(TEST_DB))
    tables = {t: [(c["name"], str(c["type"]).split(" WITH")[0]) for c in insp.get_columns(t)]
              for t in insp.get_table_names() if t != "alembic_version"}
    fks = {(t, fk["constrained_columns"][0], fk["referred_table"]) for t in tables for fk in insp.get_foreign_keys(t)}
    return tables, fks


def _expected(extra=None):
    out = {t: [(c, PG[k]) for c, k in cols] for t, cols in ERD.items()}
    for t, cols in (extra or {}).items():
        out[t] = out[t] + [(c, PG[k]) for c, k in cols]
    return out


@pytest.fixture(scope="module")
def cfg():
    c = alembic_cfg()
    command.downgrade(c, "base")
    yield c
    command.upgrade(c, "head")


def test_0001_is_exactly_the_erd(cfg):
    command.upgrade(cfg, "0001_erd_baseline")
    tables, fks = _schema()
    assert tables == _expected()
    assert fks == ERD_FKS


def test_head_is_erd_plus_approved_additions(cfg):
    command.upgrade(cfg, "head")
    tables, fks = _schema()
    assert tables == _expected(ADDITIONS)
    assert fks == ERD_FKS | {("audit_entry", "case_id", "dental_case")}


def test_downgrade_to_base_and_back(cfg):
    command.downgrade(cfg, "base")
    assert _schema()[0] == {}
    command.upgrade(cfg, "head")


def test_check_and_unique_constraints(cfg):
    command.upgrade(cfg, "head")
    e = create_engine(TEST_DB)
    lab = uuid.uuid4()
    user = uuid.uuid4()
    with e.begin() as c:
        c.execute(text("insert into lab(lab_id,name,status) values (:l,'L','active')"), {"l": lab})
        c.execute(text("insert into app_user(user_id,lab_id,email,password_hash,role,active) "
                       "values (:u,:l,'a@b.c','x','lab_technician',true)"), {"u": user, "l": lab})
    bad = [
        "insert into app_user(lab_id,email,password_hash,role,active) values (:l,'z@b.c','x','dentist',true)",
        "insert into app_user(lab_id,email,password_hash,role,active) values (:l,'a@b.c','x','lab_admin',true)",
        "insert into dental_case(lab_id,created_by,material,shade,restoration,status,case_number) "
        "values (:l,:u,'gold','A1','single_crown','queued',1)",
        "insert into dental_case(lab_id,created_by,material,shade,restoration,status,case_number,target_fdi) "
        "values (:l,:u,'zirconia','A1','single_crown','queued',1,99)",
    ]
    for sql in bad:
        with pytest.raises(IntegrityError), e.begin() as c:
            c.execute(text(sql), {"l": lab, "u": user})
    ins = ("insert into dental_case(lab_id,created_by,material,shade,restoration,status,case_number) "
           "values (:l,:u,'zirconia','A1','single_crown','queued',1042)")
    with e.begin() as c:
        c.execute(text(ins), {"l": lab, "u": user})
    with pytest.raises(IntegrityError), e.begin() as c:  # A3 unique per lab
        c.execute(text(ins), {"l": lab, "u": user})


def test_seed_is_idempotent(cfg):
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    from sqlalchemy.orm import Session

    from app.domain.models import User
    from app.scripts.seed import seed
    with Session(create_engine(TEST_DB)) as s:
        assert seed(s) is True
        assert seed(s) is False
        u = s.query(User).filter_by(email="tech@demo.lab").one()
        assert u.check_password("demo1234") and not u.check_password("nope")
