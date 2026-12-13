"""POC additions approved on 2026-12-09 (DATABASE_DESIGN.md §4, DECISIONS.md): A1-A4 only.

A1 app_user.display_name               (C-11)
A2 audit_entry.case_id, entity_id, actor_label; user_id nullable  (C-04)
A3 dental_case.case_number, unique per lab  (C-14)
A4 scan.original_name                   (C-06)

Revision ID: 0002_poc_additions
Revises: 0001_erd_baseline
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0002_poc_additions"
down_revision = "0001_erd_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A1
    op.add_column("app_user", sa.Column("display_name", sa.Text, nullable=False, server_default=""))
    # A2 (user_id is already nullable in 0001 for system actions; kept explicit here)
    op.alter_column("audit_entry", "user_id", nullable=True)
    op.add_column("audit_entry", sa.Column("case_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_audit_entry_case_id", "audit_entry", "dental_case", ["case_id"], ["case_id"])
    op.create_index("ix_audit_entry_case_id", "audit_entry", ["case_id"])
    op.add_column("audit_entry", sa.Column("entity_id", UUID(as_uuid=True), nullable=True))
    op.add_column("audit_entry", sa.Column("actor_label", sa.Text, nullable=True))
    # A3: existing rows (none in a fresh install) are numbered per lab by creation order
    op.add_column("dental_case", sa.Column("case_number", sa.Integer, nullable=True))
    op.execute("""UPDATE dental_case d SET case_number = n.rn FROM (
                    SELECT case_id, 1000 + row_number() OVER (PARTITION BY lab_id ORDER BY created_at) AS rn
                    FROM dental_case) n WHERE d.case_id = n.case_id""")
    op.alter_column("dental_case", "case_number", nullable=False)
    op.create_unique_constraint("uq_dental_case_lab_number", "dental_case", ["lab_id", "case_number"])
    # A4
    op.add_column("scan", sa.Column("original_name", sa.Text, nullable=True))


def downgrade() -> None:
    op.drop_column("scan", "original_name")
    op.drop_constraint("uq_dental_case_lab_number", "dental_case", type_="unique")
    op.drop_column("dental_case", "case_number")
    op.drop_column("audit_entry", "actor_label")
    op.drop_column("audit_entry", "entity_id")
    op.drop_index("ix_audit_entry_case_id", "audit_entry")
    op.drop_constraint("fk_audit_entry_case_id", "audit_entry", type_="foreignkey")
    op.drop_column("audit_entry", "case_id")
    op.drop_column("app_user", "display_name")
