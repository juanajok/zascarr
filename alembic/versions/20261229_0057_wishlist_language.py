"""BL-IDIOMA1: idioma de descarga preferido por deseo.

Revision ID: 0057
Revises: 0056
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("wishlist", sa.Column("language", sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column("wishlist", "language")
