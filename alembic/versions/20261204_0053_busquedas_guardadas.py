"""BL-BIB5: búsquedas guardadas de la Biblioteca.

Revision ID: 0053
Revises: 0052

Aditiva: una tabla nueva, sin datos ni cambios en las existentes.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "library_saved_views",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("query", sa.String(4096), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("length(btrim(name)) BETWEEN 1 AND 80",
                           name="ck_library_saved_views_name"),
        sa.CheckConstraint("query <> ''", name="ck_library_saved_views_query"),
    )
    op.create_index("uq_library_saved_views_name_lower", "library_saved_views",
                    [sa.text("lower(name)")], unique=True)
    # Sobre `md5(query)`: 4096 caracteres no caben en una entrada de B-tree (tope 2704 bytes).
    op.create_index("uq_library_saved_views_query", "library_saved_views",
                    [sa.text("md5(query)")], unique=True)


def downgrade() -> None:
    op.drop_index("uq_library_saved_views_query", table_name="library_saved_views")
    op.drop_index("uq_library_saved_views_name_lower", table_name="library_saved_views")
    op.drop_table("library_saved_views")
