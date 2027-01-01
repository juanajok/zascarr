"""BL-CAND1: candidatos encontrados guardados en el deseo.

Revision ID: 0056
Revises: 0055

Aditiva: una columna JSONB con lista vacía por defecto. Los deseos existentes
quedan sin candidatos y siguen searchables como hasta ahora.
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0056"
down_revision = "0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "wishlist",
        sa.Column("candidates", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
                  server_default=sa.text("'[]'::jsonb")),
    )


def downgrade() -> None:
    op.drop_column("wishlist", "candidates")
