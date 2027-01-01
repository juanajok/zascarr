"""BL-IA03, pieza E: libro de gasto de «Investigar con IA» (`ia_gasto`).

Revision ID: 0054
Revises: 0053

Aditiva: una tabla nueva, sin datos ni cambios en las existentes. Una fila por mes natural con
los euros reservados, las peticiones y si la función quedó detenida (decisión E1 del PO).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ia_gasto",
        sa.Column("mes", sa.Date(), primary_key=True),
        sa.Column("reservado_eur", sa.Numeric(12, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("peticiones", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("detenida", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.CheckConstraint("reservado_eur >= 0", name="ck_ia_gasto_reservado"),
        sa.CheckConstraint("peticiones >= 0", name="ck_ia_gasto_peticiones"),
    )


def downgrade() -> None:
    op.drop_table("ia_gasto")
