"""BL-AUT1 (#1739): un personaje repetido queda como otro nombre del que eliges.

Revision ID: 0062
Revises: 0061

Lo mismo que la 0061 con los autores. Aditiva; bajarla separa antes a los personajes unidos.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("characters", sa.Column("unido_a_id", postgresql.UUID(as_uuid=True)))
    op.add_column("characters", sa.Column("creditos_unidos", postgresql.JSONB))
    op.create_foreign_key("fk_characters_unido_a", "characters", "characters",
                          ["unido_a_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint("ck_characters_no_unido_a_si_mismo", "characters",
                               "unido_a_id <> id")
    op.create_index("ix_characters_unido_a_id", "characters", ["unido_a_id"],
                    postgresql_where=sa.text("unido_a_id IS NOT NULL"))


def downgrade() -> None:
    op.execute("""
        INSERT INTO issue_characters (issue_id, character_id, is_main)
        SELECT i.id, c.id, (x->>'principal')::boolean
        FROM characters c
        CROSS JOIN LATERAL jsonb_array_elements(c.creditos_unidos) x
        JOIN issues i ON i.id = (x->>'numero')::uuid
        WHERE c.unido_a_id IS NOT NULL
        ON CONFLICT DO NOTHING
    """)
    op.execute("""
        DELETE FROM issue_characters ic
        USING characters c CROSS JOIN LATERAL jsonb_array_elements(c.creditos_unidos) x
        WHERE c.unido_a_id = ic.character_id AND ic.issue_id = (x->>'numero')::uuid
          AND NOT (x->>'ya_era_suyo')::boolean
    """)
    op.drop_index("ix_characters_unido_a_id", table_name="characters")
    op.drop_constraint("ck_characters_no_unido_a_si_mismo", "characters", type_="check")
    op.drop_constraint("fk_characters_unido_a", "characters", type_="foreignkey")
    op.drop_column("characters", "creditos_unidos")
    op.drop_column("characters", "unido_a_id")
