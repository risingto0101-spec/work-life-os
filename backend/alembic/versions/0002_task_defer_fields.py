"""tasks: 新增 defer_count / defer_reason / last_deferred_at

Revision ID: 0002_task_defer_fields
Revises: 0001_baseline
Create Date: 2026-11-30

说明：启动时 app.services.db_init 会用幂等 ALTER 自动补列，
本脚本供手工 `alembic upgrade head` 时使用，两者效果一致。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_task_defer_fields"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("defer_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("defer_reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("last_deferred_at", sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("last_deferred_at")
        batch.drop_column("defer_reason")
        batch.drop_column("defer_count")
