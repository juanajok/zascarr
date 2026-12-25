"""BL-OBJ1: «Quiero leer», series y sagas que la persona se propone leer.

Revision ID: 0055
Revises: 0054

Aditiva: una tabla nueva, sin datos ni cambios en las existentes.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0055"
down_revision = "0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reading_goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("series_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("series.id", ondelete="CASCADE"), unique=True),
        sa.Column("story_arc_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("story_arcs.id", ondelete="CASCADE"), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("num_nonnulls(series_id, story_arc_id) = 1",
                           name="ck_reading_goals_un_destino"),
    )


def downgrade() -> None:
    op.drop_table("reading_goals")
