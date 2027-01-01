"""add users and sessions, and let a workspace belong to a user

Works with the previous version of the app still running: it only ever writes guest workspaces.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

OWNED = ('documents', 'processing_runs', 'model_answers', 'facts', 'fact_corrections', 'assessments', 'decisions', 'audit_events')


def moment(name: str, **options) -> sa.Column:
    return sa.Column(name, postgresql.TIMESTAMP(timezone=True), nullable=False, **options)


def follow_application(onupdate: str | None) -> None:
    for table in OWNED:
        name = f'fk_{table}_application_id_workspace_id'
        op.drop_constraint(name, table, type_='foreignkey')
        op.create_foreign_key(name, table, 'applications', ['application_id', 'workspace_id'], ['id', 'workspace_id'], ondelete='CASCADE', onupdate=onupdate)


def upgrade() -> None:
    now = sa.text('clock_timestamp()')
    op.create_table(
        'users',
        sa.Column('google_sub', sa.String(), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        moment('last_sign_in_at', server_default=now),
        sa.Column('id', sa.Uuid(), nullable=False),
        moment('created_at', server_default=now),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
        sa.UniqueConstraint('google_sub', name=op.f('uq_users_google_sub')),
    )
    op.create_table(
        'user_sessions',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('token_hash', sa.String(), nullable=False),
        moment('expires_at'),
        sa.Column('id', sa.Uuid(), nullable=False),
        moment('created_at', server_default=now),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_sessions_user_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_user_sessions')),
        sa.UniqueConstraint('token_hash', name=op.f('uq_user_sessions_token_hash')),
    )
    op.create_index(op.f('ix_user_sessions_user_id'), 'user_sessions', ['user_id'])
    op.create_index(op.f('ix_user_sessions_expires_at'), 'user_sessions', ['expires_at'])
    op.add_column('workspaces', sa.Column('user_id', sa.Uuid(), nullable=True))
    op.alter_column('workspaces', 'token_hash', nullable=True)
    op.create_foreign_key(op.f('fk_workspaces_user_id'), 'workspaces', 'users', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_unique_constraint(op.f('uq_workspaces_user_id'), 'workspaces', ['user_id'])
    op.create_check_constraint(op.f('ck_workspaces_one_owner'), 'workspaces', '(user_id IS NULL) <> (token_hash IS NULL)')
    follow_application('CASCADE')


def downgrade() -> None:
    """Deletes every account with its applications: the previous version has no way to reach them."""
    follow_application(None)
    op.execute('DELETE FROM workspaces WHERE user_id IS NOT NULL')
    op.drop_constraint(op.f('ck_workspaces_one_owner'), 'workspaces', type_='check')
    op.drop_column('workspaces', 'user_id')
    op.alter_column('workspaces', 'token_hash', nullable=False)
    op.drop_table('user_sessions')
    op.drop_table('users')
