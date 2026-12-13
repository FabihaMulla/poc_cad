"""tooth_template, material_rule (read-only seed in the POC)."""
import uuid

from sqlalchemy import Float, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, uuid_pk


class ToothTemplate(Base):
    __tablename__ = "tooth_template"
    template_id: Mapped[uuid.UUID] = uuid_pk()
    fdi: Mapped[int] = mapped_column(Integer, nullable=False)
    mesh_key: Mapped[str] = mapped_column(Text, nullable=False)


class MaterialRule(Base):
    __tablename__ = "material_rule"
    rule_id: Mapped[uuid.UUID] = uuid_pk()
    material: Mapped[str] = mapped_column(Text, nullable=False)
    min_thickness: Mapped[float] = mapped_column(Float, nullable=False)
