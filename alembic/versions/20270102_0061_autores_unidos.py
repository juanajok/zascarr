"""BL-AUT1 (#1739): un autor repetido queda como otro nombre del que eliges.

Revision ID: 0061
Revises: 0060

Aditiva: dos columnas vacías en `creators`. Bajarla separa antes a los autores unidos: sin las
columnas, sus créditos se quedarían para siempre en el elegido.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("creators", sa.Column("unido_a_id", postgresql.UUID(as_uuid=True)))
    op.add_column("creators", sa.Column("creditos_unidos", postgresql.JSONB))
    op.create_foreign_key("fk_creators_unido_a", "creators", "creators",
                          ["unido_a_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint("ck_creators_no_unido_a_si_mismo", "creators", "unido_a_id <> id")
    op.create_index("ix_creators_unido_a_id", "creators", ["unido_a_id"],
                    postgresql_where=sa.text("unido_a_id IS NOT NULL"))


def downgrade() -> None:
    op.execute("""
        INSERT INTO issue_creators (issue_id, creator_id, role)
        SELECT i.id, c.id, (x->>'papel')::creator_role
        FROM creators c
        CROSS JOIN LATERAL jsonb_array_elements(c.creditos_unidos) x
        JOIN issues i ON i.id = (x->>'numero')::uuid
        WHERE c.unido_a_id IS NOT NULL
        ON CONFLICT DO NOTHING
    """)
    op.execute("""
        DELETE FROM issue_creators ic
        USING creators c CROSS JOIN LATERAL jsonb_array_elements(c.creditos_unidos) x
        WHERE c.unido_a_id = ic.creator_id AND ic.issue_id = (x->>'numero')::uuid
          AND ic.role::text = x->>'papel' AND NOT (x->>'ya_era_suyo')::boolean
    """)
    op.drop_index("ix_creators_unido_a_id", table_name="creators")
    op.drop_constraint("ck_creators_no_unido_a_si_mismo", "creators", type_="check")
    op.drop_constraint("fk_creators_unido_a", "creators", type_="foreignkey")
    op.drop_column("creators", "creditos_unidos")
    op.drop_column("creators", "unido_a_id")
