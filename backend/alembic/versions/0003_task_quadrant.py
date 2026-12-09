"""tasks: 新增显式象限字段 quadrant

Revision ID: 0003_task_quadrant
Revises: 0002_task_defer_fields
Create Date: 2026-11-30

说明：仅靠 urgency/importance 无法区分「未分类」与「不重要不紧急」，
因此单独存一列 q1/q2/q3/q4，NULL 表示尚未判断。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_task_quadrant"
down_revision = "0002_task_defer_fields"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("quadrant", sa.String(length=4), nullable=True))


def downgrade():
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("quadrant")
