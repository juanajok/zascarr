"""U61: quita de los géneros los códigos de Comic Vine (`CVDB45955`).

Revision ID: 0059
Revises: 0058

Solo borra las filas de `genres` cuyo nombre entero es un código; sus vínculos
con las series caen por la clave ajena. Así las fuentes pueden poner géneros a
esas series, que parecían tenerlos ya. Mismo criterio que
`core/importer_triage.py`, que desde ahora no los guarda.
"""
from __future__ import annotations

from alembic import op

revision = "0059"
down_revision = "0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(r"DELETE FROM genres WHERE name ~* '^\[?cvdb[0-9]+\]?$'")


def downgrade() -> None:
    """Nada que deshacer: no eran géneros y el código sigue en el ComicInfo del archivo."""
