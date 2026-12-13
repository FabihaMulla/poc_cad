"""ERD baseline: the 15 tables of ALL_erd.png, exactly as drawn (names, types, FKs).

Nullability, CHECK value sets and indexes are not in the ERD; they follow DATABASE_DESIGN.md §2.

Revision ID: 0001_erd_baseline
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0001_erd_baseline"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def pk(name: str) -> sa.Column:
    return sa.Column(name, UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def fk(name: str, target: str, nullable: bool = False, ondelete: str | None = None) -> sa.Column:
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def now(name: str) -> sa.Column:
    return sa.Column(name, TS, nullable=False, server_default=sa.func.now())


def check(table: str, name: str, column: str, values: tuple[str, ...]) -> sa.CheckConstraint:
    return sa.CheckConstraint(f"{column} IN ({', '.join(repr(v) for v in values)})", name=f"ck_{table}_{name}")


ACTIVE = ("active", "inactive")
ROLES = ("lab_technician", "lab_admin", "platform_admin")
CASE_STATUS = ("queued", "processing", "ready_for_review", "dentist_approval", "exported", "failed")
MATERIALS = ("zirconia", "metal", "pfm")
SHADES = ("A1", "A2", "A3", "A3.5", "A4", "B1", "B2", "B3", "B4", "C1", "C2", "C3", "C4", "D2", "D3", "D4")
JOB_TYPES = ("segmentation", "tooth_extraction", "gumline", "margin", "contacts", "insertion", "undercut",
             "report", "export", "evaluation", "crown", "constraint_check", "mesh_repair")
JOB_STATUS = ("queued", "running", "succeeded", "failed", "cancelled")
DESIGN_STATUS = ("draft", "ready_for_review", "approved", "exported")

# (table, fk columns) for the "index every FK" rule
FK_INDEXES = {
    "subscription": ("lab_id", "plan_id"), "app_user": ("lab_id",), "audit_entry": ("lab_id", "user_id"),
    "notification": ("user_id",), "dental_case": ("lab_id", "created_by"), "usage_record": ("lab_id", "case_id"),
    "scan": ("case_id",), "job": ("case_id",), "tooth_region": ("job_id",), "design": ("case_id", "parent_id"),
    "export_file": ("design_id",),
}


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")  # gen_random_uuid() (built in from PG13; harmless)

    op.create_table("plan", pk("plan_id"),
                    sa.Column("name", sa.Text, nullable=False),
                    sa.Column("monthly_limit", sa.Integer, nullable=False),
                    sa.Column("price_usd", sa.Float, nullable=False))
    op.create_table("lab", pk("lab_id"),
                    sa.Column("name", sa.Text, nullable=False),
                    sa.Column("status", sa.Text, nullable=False),
                    now("created_at"),
                    check("lab", "status", "status", ACTIVE))
    op.create_table("subscription", pk("subscription_id"),
                    fk("lab_id", "lab.lab_id"), fk("plan_id", "plan.plan_id"),
                    sa.Column("status", sa.Text, nullable=False),
                    sa.Column("renews_on", sa.Date),
                    check("subscription", "status", "status", ACTIVE))
    op.create_table("app_user", pk("user_id"),
                    fk("lab_id", "lab.lab_id"),
                    sa.Column("email", sa.Text, nullable=False),
                    sa.Column("password_hash", sa.Text, nullable=False),
                    sa.Column("role", sa.Text, nullable=False),
                    sa.Column("active", sa.Boolean, nullable=False),
                    sa.UniqueConstraint("email", name="uq_app_user_email"),
                    check("app_user", "role", "role", ROLES))
    op.create_table("audit_entry", pk("audit_id"),
                    fk("lab_id", "lab.lab_id"), fk("user_id", "app_user.user_id", nullable=True),
                    sa.Column("action", sa.Text, nullable=False),
                    sa.Column("entity_type", sa.Text, nullable=False),
                    now("at"))
    op.create_table("notification", pk("notification_id"),
                    fk("user_id", "app_user.user_id"),
                    sa.Column("text", sa.Text, nullable=False),
                    sa.Column("read_at", TS))
    op.create_table("dental_case", pk("case_id"),
                    fk("lab_id", "lab.lab_id"), fk("created_by", "app_user.user_id"),
                    sa.Column("target_fdi", sa.Integer),
                    sa.Column("restoration", sa.Text, nullable=False),
                    sa.Column("material", sa.Text, nullable=False),
                    sa.Column("shade", sa.Text, nullable=False),
                    sa.Column("status", sa.Text, nullable=False),
                    now("created_at"),
                    check("dental_case", "status", "status", CASE_STATUS),
                    check("dental_case", "restoration", "restoration", ("single_crown",)),
                    check("dental_case", "material", "material", MATERIALS),
                    check("dental_case", "shade", "shade", SHADES),
                    sa.CheckConstraint("target_fdi IS NULL OR (target_fdi BETWEEN 11 AND 48)",
                                       name="ck_dental_case_target_fdi"))
    op.create_table("usage_record", pk("usage_id"),
                    fk("lab_id", "lab.lab_id"), fk("case_id", "dental_case.case_id"),
                    now("recorded_at"))
    op.create_table("scan", pk("scan_id"),
                    fk("case_id", "dental_case.case_id", ondelete="CASCADE"),
                    sa.Column("file_key", sa.Text, nullable=False),
                    sa.Column("format", sa.Text, nullable=False),
                    sa.Column("jaw", sa.Text, nullable=False),
                    sa.Column("size_bytes", sa.Integer, nullable=False),
                    check("scan", "format", "format", ("stl", "ply", "obj")),
                    check("scan", "jaw", "jaw", ("upper", "lower")))
    op.create_table("job", pk("job_id"),
                    fk("case_id", "dental_case.case_id", ondelete="CASCADE"),
                    sa.Column("type", sa.Text, nullable=False),
                    sa.Column("status", sa.Text, nullable=False),
                    sa.Column("model_version", sa.Text),
                    sa.Column("started_at", TS),
                    sa.Column("finished_at", TS),
                    sa.Column("error", sa.Text),
                    check("job", "type", "type", JOB_TYPES),
                    check("job", "status", "status", JOB_STATUS))
    op.create_table("tooth_region", pk("region_id"),
                    fk("job_id", "job.job_id", ondelete="CASCADE"),
                    sa.Column("fdi", sa.Integer, nullable=False),
                    sa.Column("face_count", sa.Integer, nullable=False),
                    sa.Column("confidence", sa.Float, nullable=False),
                    sa.CheckConstraint("fdi BETWEEN 11 AND 48", name="ck_tooth_region_fdi"))
    op.create_table("design", pk("design_id"),
                    fk("case_id", "dental_case.case_id", ondelete="CASCADE"),
                    fk("parent_id", "design.design_id", nullable=True),
                    sa.Column("version", sa.Integer, nullable=False),
                    sa.Column("mesh_key", sa.Text),
                    sa.Column("margin_key", sa.Text),
                    sa.Column("status", sa.Text, nullable=False),
                    now("created_at"),
                    sa.UniqueConstraint("case_id", "version", name="uq_design_case_version"),
                    check("design", "status", "status", DESIGN_STATUS))
    op.create_table("export_file", pk("export_id"),
                    fk("design_id", "design.design_id", ondelete="CASCADE"),
                    sa.Column("stl_key", sa.Text),
                    sa.Column("metadata_key", sa.Text),
                    now("created_at"))
    op.create_table("tooth_template", pk("template_id"),
                    sa.Column("fdi", sa.Integer, nullable=False),
                    sa.Column("mesh_key", sa.Text, nullable=False))
    op.create_table("material_rule", pk("rule_id"),
                    sa.Column("material", sa.Text, nullable=False),
                    sa.Column("min_thickness", sa.Float, nullable=False))

    for table, cols in FK_INDEXES.items():
        for c in cols:
            op.create_index(f"ix_{table}_{c}", table, [c])
    op.create_index("ix_dental_case_lab_created", "dental_case", ["lab_id", sa.text("created_at DESC")])
    op.create_index("ix_job_case_type_started", "job", ["case_id", "type", sa.text("started_at DESC")])
    op.create_index("ix_audit_entry_lab_at", "audit_entry", ["lab_id", sa.text("at DESC")])


def downgrade() -> None:
    for t in ("material_rule", "tooth_template", "export_file", "design", "tooth_region", "job", "scan",
              "usage_record", "dental_case", "notification", "audit_entry", "app_user", "subscription", "lab",
              "plan"):
        op.drop_table(t)
