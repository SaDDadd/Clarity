"""fix jti length

Revision ID: a0621f8655b3
Revises: 6b013bed3edc
Create Date: 2026-12-13 22:28:24.857222

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a0621f8655b3'
down_revision: Union[str, Sequence[str], None] = '6b013bed3edc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        'refresh_tokens',
        'jti',
        existing_type=sa.String(length=34),
        type_=sa.String(length=36),
        existing_nullable=False,
    )

def downgrade() -> None:
    op.alter_column(
        'refresh_tokens',
        'jti',
        existing_type=sa.String(length=36),
        type_=sa.String(length=34),
        existing_nullable=False,
    )