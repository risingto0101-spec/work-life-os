"""baseline: 初始表结构由 app.models 的 metadata 创建

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-30
"""
from __future__ import annotations

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """基线版本：表结构已由 Base.metadata.create_all 建立，此处只做版本标记。"""
    pass


def downgrade():
    pass
