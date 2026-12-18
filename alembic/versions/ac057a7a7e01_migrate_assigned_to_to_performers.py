"""migrate assigned_to to performers

Revision ID: ac057a7a7e01
Revises: a0621f8655b3
Create Date: 2026-12-19 00:03:37.949397

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ac057a7a7e01'
down_revision: Union[str, Sequence[str], None] = 'a0621f8655b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    inspector = _inspector()
    tables = set(inspector.get_table_names())
    if 'performers' not in tables:
        op.create_table(
            'performers',
            sa.Column('project_id', sa.Integer(), nullable=False),
            sa.Column('task_id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['project_id'], ['projects.project_id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['task_id'], ['tasks.task_id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.user_id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('task_id', 'user_id'),
        )
    else:
        inspector = _inspector()
        columns = {c['name'] for c in inspector.get_columns('performers')}
        pk = inspector.get_pk_constraint('performers')
        pk_cols = list(pk.get('constrained_columns') or [])
        if 'id' in columns:
            op.execute("""
                DELETE p1 FROM performers p1
                JOIN performers p2
                  ON p1.task_id = p2.task_id
                 AND p1.user_id = p2.user_id
                 AND p1.id > p2.id
            """)
            op.execute("ALTER TABLE performers DROP PRIMARY KEY")
            op.drop_column('performers', 'id')
            op.execute("ALTER TABLE performers ADD PRIMARY KEY (task_id, user_id)")
        elif pk_cols != ['task_id', 'user_id']:
            op.execute("ALTER TABLE performers DROP PRIMARY KEY")
            op.execute("ALTER TABLE performers ADD PRIMARY KEY (task_id, user_id)")
    inspector = _inspector()
    existing_indexes = {i['name'] for i in inspector.get_indexes('performers')}
    if 'ix_performers_user_id' not in existing_indexes:
        op.create_index('ix_performers_user_id', 'performers', ['user_id'])
    if 'ix_performers_project_id_user_id' not in existing_indexes:
        op.create_index(
            'ix_performers_project_id_user_id', 'performers', ['project_id', 'user_id']
        )
    inspector = _inspector()
    task_columns = {c['name'] for c in inspector.get_columns('tasks')}
    if 'assigned_to' in task_columns:
        op.execute("""
            INSERT INTO performers (project_id, task_id, user_id)
            SELECT t.project_id, t.task_id, t.assigned_to
            FROM tasks t
            WHERE t.assigned_to IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM performers p
                  WHERE p.task_id = t.task_id
                    AND p.user_id = t.assigned_to
              )
        """)
        for fk in inspector.get_foreign_keys('tasks'):
            if 'assigned_to' in (fk.get('constrained_columns') or []):
                op.drop_constraint(fk['name'], 'tasks', type_='foreignkey')
        op.drop_column('tasks', 'assigned_to')


def downgrade() -> None:
    inspector = _inspector()
    task_columns = {c['name'] for c in inspector.get_columns('tasks')}
    if 'assigned_to' not in task_columns:
        op.add_column('tasks', sa.Column('assigned_to', sa.Integer(), nullable=True))
        op.create_foreign_key(
            'tasks_assigned_to_fkey', 'tasks', 'users',
            ['assigned_to'], ['user_id'], ondelete='SET NULL'
        )
    if 'performers' in {t for t in inspector.get_table_names()}:
        op.execute("""
            UPDATE tasks t
            SET t.assigned_to = (
                SELECT p.user_id FROM performers p
                WHERE p.task_id = t.task_id
                ORDER BY p.user_id
                LIMIT 1
            )
            WHERE EXISTS (SELECT 1 FROM performers p WHERE p.task_id = t.task_id)
        """)
        op.drop_table('performers')
