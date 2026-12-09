# -*- coding: utf-8 -*-
"""Work-Life OS 数据模型（16 张表，Phase 1 一次性建好，后续阶段只加字段/接口）。

约定：
- 主键统一 TEXT(UUID4)
- 时间统一按本机本地时间存储（naive DateTime），时区记录在 settings.timezone
- 重要业务表带 deleted_at 软删除
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def new_id():
    return str(uuid.uuid4())


def now():
    return datetime.now()


class TimestampMixin(object):
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=new_id)
    name = Column(String(64), nullable=False, default="我")
    timezone = Column(String(64), nullable=False, default="Asia/Shanghai")
    preferences = Column(Text, nullable=True)  # JSON


class Domain(Base, TimestampMixin):
    __tablename__ = "domains"
    id = Column(String(36), primary_key=True, default=new_id)
    name = Column(String(64), nullable=False)
    color = Column(String(16), nullable=False, default="#4b41b5")
    icon = Column(String(32), nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    is_hidden = Column(Boolean, nullable=False, default=False)
    deleted_at = Column(DateTime, nullable=True)


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    id = Column(String(36), primary_key=True, default=new_id)
    name = Column(String(128), nullable=False)
    space = Column(String(8), nullable=False, default="life")  # life / work
    domain_id = Column(String(36), ForeignKey("domains.id", ondelete="SET NULL"), nullable=True)
    description = Column(Text, nullable=True)
    goal = Column(Text, nullable=True)
    start_date = Column(Date, nullable=True)
    due_date = Column(Date, nullable=True)
    status = Column(String(24), nullable=False, default="active")
    progress_cached = Column(Integer, nullable=False, default=0)
    deleted_at = Column(DateTime, nullable=True)
    milestones = relationship("Milestone", back_populates="project", cascade="save-update, merge")


class Milestone(Base, TimestampMixin):
    __tablename__ = "milestones"
    id = Column(String(36), primary_key=True, default=new_id)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(128), nullable=False)
    due_date = Column(Date, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    deleted_at = Column(DateTime, nullable=True)
    project = relationship("Project", back_populates="milestones")


class Task(Base, TimestampMixin):
    __tablename__ = "tasks"
    id = Column(String(36), primary_key=True, default=new_id)
    title = Column(String(200), nullable=False)
    space = Column(String(8), nullable=False, default="life")  # life / work
    description = Column(Text, nullable=True)
    domain_id = Column(String(36), ForeignKey("domains.id", ondelete="SET NULL"), nullable=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    milestone_id = Column(String(36), ForeignKey("milestones.id", ondelete="SET NULL"), nullable=True)
    priority = Column(String(4), nullable=False, default="P2")  # P0-P3
    urgency = Column(Integer, nullable=False, default=0)
    importance = Column(Integer, nullable=False, default=0)
    # 象限显式标记 q1/q2/q3/q4；NULL = 还没判断（未分类）。
    # 仅靠 urgency/importance 无法区分「未分类」和「不重要不紧急」，故单独存一份。
    quadrant = Column(String(4), nullable=True)
    estimated_duration = Column(Integer, nullable=True)  # 分钟
    actual_duration = Column(Integer, nullable=True)
    due_date = Column(DateTime, nullable=True)
    planned_start = Column(DateTime, nullable=True)
    planned_end = Column(DateTime, nullable=True)
    status = Column(String(16), nullable=False, default="inbox")
    source = Column(String(16), nullable=False, default="quick")
    repeat_rule = Column(Text, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    deferred_from = Column(DateTime, nullable=True)
    defer_count = Column(Integer, nullable=False, default=0)  # 延期次数（Phase 2 新增，用于延期趋势）
    defer_reason = Column(Text, nullable=True)  # 最近一次延期原因（用户可留空）
    last_deferred_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True)
    subtasks = relationship("Subtask", back_populates="task", cascade="save-update, merge")

    __table_args__ = (
        Index("ix_tasks_status", "status"),
        Index("ix_tasks_due", "due_date"),
        Index("ix_tasks_domain", "domain_id"),
        Index("ix_tasks_project", "project_id"),
    )


class Subtask(Base, TimestampMixin):
    __tablename__ = "subtasks"
    id = Column(String(36), primary_key=True, default=new_id)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    is_done = Column(Boolean, nullable=False, default=False)
    sort_order = Column(Integer, nullable=False, default=0)
    deleted_at = Column(DateTime, nullable=True)
    task = relationship("Task", back_populates="subtasks")


class CalendarEvent(Base, TimestampMixin):
    __tablename__ = "calendar_events"
    id = Column(String(36), primary_key=True, default=new_id)
    title = Column(String(200), nullable=True)
    space = Column(String(8), nullable=False, default="life")  # life / work
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    start = Column(DateTime, nullable=False)
    end = Column(DateTime, nullable=False)
    event_type = Column(String(16), nullable=False, default="other")
    is_fixed = Column(Boolean, nullable=False, default=False)
    buffer_minutes = Column(Integer, nullable=False, default=0)
    note = Column(Text, nullable=True)
    # Phase 3 新增：领域用于日历配色；source 区分 手动 / 作息模板 / 任务排期 / AI 建议
    domain_id = Column(String(36), nullable=True)
    source = Column(String(16), nullable=False, default="manual")
    deleted_at = Column(DateTime, nullable=True)

    __table_args__ = (Index("ix_events_range", "start", "end"),)


class DailyReview(Base, TimestampMixin):
    __tablename__ = "daily_reviews"
    id = Column(String(36), primary_key=True, default=new_id)
    date = Column(Date, nullable=False, unique=True)
    note = Column(Text, nullable=True)
    done_summary = Column(Text, nullable=True)
    unfinished_snapshot = Column(Text, nullable=True)  # JSON
    top3_tomorrow = Column(Text, nullable=True)  # JSON


class ShutdownRecord(Base, TimestampMixin):
    __tablename__ = "shutdown_records"
    id = Column(String(36), primary_key=True, default=new_id)
    date = Column(Date, nullable=False, unique=True)
    done_today = Column(Text, nullable=True)
    unfinished = Column(Text, nullable=True)
    must_tomorrow = Column(Text, nullable=True)
    need_confirm = Column(Text, nullable=True)
    top3_tomorrow = Column(Text, nullable=True)  # JSON
    finished_at = Column(DateTime, nullable=True)


class WorryRecord(Base, TimestampMixin):
    __tablename__ = "worry_records"
    id = Column(String(36), primary_key=True, default=new_id)
    content = Column(Text, nullable=False)
    need_action = Column(Boolean, nullable=False, default=False)
    next_review_at = Column(DateTime, nullable=True)
    related_task_id = Column(String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(16), nullable=False, default="open")
    deleted_at = Column(DateTime, nullable=True)


class WeeklyReview(Base, TimestampMixin):
    __tablename__ = "weekly_reviews"
    id = Column(String(36), primary_key=True, default=new_id)
    week_start = Column(Date, nullable=False, unique=True)
    week_end = Column(Date, nullable=False)
    answers = Column(Text, nullable=True)  # JSON 6问
    ai_report = Column(Text, nullable=True)  # JSON facts/insights/suggestions
    user_edited_report = Column(Text, nullable=True)
    data_snapshot = Column(Text, nullable=True)  # JSON


class EnergyLog(Base, TimestampMixin):
    __tablename__ = "energy_logs"
    id = Column(String(36), primary_key=True, default=new_id)
    date = Column(Date, nullable=False, unique=True)
    sleep_quality = Column(Integer, nullable=True)
    energy = Column(Integer, nullable=True)
    stress = Column(Integer, nullable=True)
    note = Column(Text, nullable=True)


class AiConversation(Base, TimestampMixin):
    __tablename__ = "ai_conversations"
    id = Column(String(36), primary_key=True, default=new_id)
    title = Column(String(200), nullable=True)
    scene = Column(String(32), nullable=False, default="free_chat")
    deleted_at = Column(DateTime, nullable=True)


class AiMessage(Base, TimestampMixin):
    __tablename__ = "ai_messages"
    id = Column(String(36), primary_key=True, default=new_id)
    conversation_id = Column(
        String(36), ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False
    )
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=True)
    tokens = Column(Integer, nullable=True)


class AiSuggestion(Base, TimestampMixin):
    __tablename__ = "ai_suggestions"
    id = Column(String(36), primary_key=True, default=new_id)
    conversation_id = Column(
        String(36), ForeignKey("ai_conversations.id", ondelete="SET NULL"), nullable=True
    )
    scene = Column(String(32), nullable=False)
    space = Column(String(8), nullable=False, default="life")  # 生成时所在的空间
    payload = Column(Text, nullable=False)  # JSON 建议全文
    status = Column(String(16), nullable=False, default="pending")
    decided_at = Column(DateTime, nullable=True)
    decision_note = Column(Text, nullable=True)

    __table_args__ = (Index("ix_suggestion_status", "status"),)


class MigrationBatch(Base, TimestampMixin):
    """批量迁移的一个批次。这张表同时充当审计记录：
    谁在什么时候、把多少条任务从哪个空间搬到了哪个空间、结果如何。
    """

    __tablename__ = "migration_batches"
    id = Column(String(36), primary_key=True, default=new_id)
    from_space = Column(String(8), nullable=False)
    to_space = Column(String(8), nullable=False)
    status = Column(String(16), nullable=False, default="success")  # success / failed / rolled_back
    total = Column(Integer, nullable=False, default=0)
    moved = Column(Integer, nullable=False, default=0)
    skipped = Column(Integer, nullable=False, default=0)
    failed = Column(Integer, nullable=False, default=0)
    dry_run = Column(Integer, nullable=False, default=0)
    message = Column(Text, nullable=True)
    rolled_back_at = Column(DateTime, nullable=True)

    __table_args__ = (Index("ix_migration_batch_status", "status"),)


class MigrationItem(Base, TimestampMixin):
    """批次明细：一条任务一行，回滚靠它定位。"""

    __tablename__ = "migration_items"
    id = Column(String(36), primary_key=True, default=new_id)
    batch_id = Column(
        String(36), ForeignKey("migration_batches.id", ondelete="CASCADE"), nullable=False
    )
    task_id = Column(String(36), nullable=True)
    task_title = Column(String(200), nullable=True)
    from_space = Column(String(8), nullable=True)
    to_space = Column(String(8), nullable=True)
    event_ids = Column(Text, nullable=True)  # JSON 数组
    status = Column(String(16), nullable=False, default="moved")  # moved / skipped / failed
    reason = Column(Text, nullable=True)

    __table_args__ = (Index("ix_migration_item_batch", "batch_id"),)


class AppSetting(Base, TimestampMixin):
    __tablename__ = "app_settings"
    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=True)  # JSON


class SpaceCorrection(Base, TimestampMixin):
    """用户手改过空间判定的词，用来让下一次判定更准。

    只记「词 → 空间」，不记原句，避免把用户原文留在库里。
    同一个词两个空间都有记录时，取 hits 高的那个；打平则视为不确定。
    """

    __tablename__ = "space_corrections"
    id = Column(String(36), primary_key=True, default=new_id)
    keyword = Column(String(64), nullable=False)
    space = Column(String(8), nullable=False)
    hits = Column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("keyword", "space", name="uq_space_correction_keyword"),
        Index("ix_space_correction_space", "space"),
    )
