"""BL-CAD2: bloqueos de cortesía persistidos por fuente y host.

Revision ID: 0057
Revises: 0056

Aditiva: una tabla pequeña con el bloqueo vigente del foro (y, en el futuro, de
otras fuentes). No hay datos que migrar; sin filas, el comportamiento es el de
siempre.
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bloqueos_cortesia",
        sa.Column("fuente", sa.String(length=32), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("bloqueada_hasta", sa.DateTime(timezone=True), nullable=False),
        sa.Column("motivo", sa.String(length=16), nullable=False),
        sa.Column("actualizada_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("fuente", "host"),
    )


def downgrade() -> None:
    op.drop_table("bloqueos_cortesia")
