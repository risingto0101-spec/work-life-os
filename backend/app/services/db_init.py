# -*- coding: utf-8 -*-
"""数据库初始化：建表 + 补齐新增字段 + 维护迁移版本号。

策略说明（重要）：
- 首次启动用 `create_all` 建全部表，简单可靠，不依赖 alembic 运行时。
- 后续阶段新增字段时，在 EXTRA_COLUMNS 里登记「表 -> [(列名, 列定义)]」，
  启动时用 PRAGMA table_info 检测缺失列并自动 ALTER TABLE ADD COLUMN。
  这样便携版在 Win7 上不需要跑 alembic 也能平滑升级旧数据库。
- alembic 目录保留完整迁移脚本，供以后需要精细控制时使用。
"""
from __future__ import annotations

from sqlalchemy import inspect, text

from ..database import Base, engine
from .. import models  # noqa: F401  注册所有表

SCHEMA_VERSION = "0007_migration"

# 新增字段登记表：幂等，已存在则跳过。SQLite 的 ADD COLUMN 只支持常量默认值或可空列。
EXTRA_COLUMNS = {
    "tasks": [
        ("defer_count", "INTEGER NOT NULL DEFAULT 0"),
        ("defer_reason", "TEXT"),
        ("last_deferred_at", "DATETIME"),
        ("quadrant", "TEXT"),
        ("space", "TEXT NOT NULL DEFAULT 'life'"),
    ],
    "projects": [
        ("space", "TEXT NOT NULL DEFAULT 'life'"),
    ],
    "calendar_events": [
        ("domain_id", "TEXT"),
        ("source", "TEXT NOT NULL DEFAULT 'manual'"),
        ("space", "TEXT NOT NULL DEFAULT 'life'"),
    ],
    "ai_suggestions": [
        ("space", "TEXT NOT NULL DEFAULT 'life'"),
    ],
}


def _ensure_columns():
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.connect() as conn:
        for table, columns in EXTRA_COLUMNS.items():
            if table not in existing_tables:
                continue
            current = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns:
                if name in current:
                    continue
                conn.execute(text("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, ddl)))
        conn.commit()


SPACE_MIGRATION_KEY = "space_migrated"

# 领域名里带这些词的，历史数据划到 WorkOS；其余留在 LifeOS。
WORK_DOMAIN_HINTS = ("工作", "职场", "会议", "汇报", "客户")


def _migrate_spaces():
    """一次性把历史数据分到两个空间。

    纯 SQL 做，不依赖 ORM 模型版本，避免升级过程中模型与库不一致。
    只跑一次：完成后写 app_settings 标记，之后用户手动调整的归属不会被覆盖。
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "app_settings" not in tables or "tasks" not in tables:
        return
    with engine.connect() as conn:
        done = conn.execute(
            text("SELECT value FROM app_settings WHERE key = :k"), {"k": SPACE_MIGRATION_KEY}
        ).fetchone()
        if done:
            return
        if "domains" in tables:
            like = " OR ".join(["name LIKE :p%d" % i for i in range(len(WORK_DOMAIN_HINTS))])
            params = {"p%d" % i: "%" + hint + "%" for i, hint in enumerate(WORK_DOMAIN_HINTS)}
            sub = "SELECT id FROM domains WHERE " + like
            for table in ("tasks", "projects", "calendar_events"):
                if table in tables:
                    conn.execute(
                        text("UPDATE %s SET space = 'work' WHERE domain_id IN (%s)" % (table, sub)),
                        params,
                    )
        conn.execute(
            text(
                "INSERT INTO app_settings (key, value, created_at, updated_at) "
                "VALUES (:k, :v, datetime('now'), datetime('now'))"
            ),
            {"k": SPACE_MIGRATION_KEY, "v": "1"},
        )
        conn.commit()


def _cleanup_orphan_events() -> int:
    """把「任务已删除、日程块还活着」的历史数据一并软删。

    老版本删任务只删任务本身，日历上因此留下了点不开的幽灵块。
    这里幂等跑一次，顺手把历史数据修干净。
    """
    sql = text(
        "UPDATE calendar_events SET deleted_at = datetime('now', 'localtime') "
        "WHERE deleted_at IS NULL AND task_id IS NOT NULL "
        "AND task_id IN (SELECT id FROM tasks WHERE deleted_at IS NOT NULL)"
    )
    with engine.connect() as conn:
        result = conn.execute(sql)
        conn.commit()
        return result.rowcount or 0


def _mute_legacy_colors() -> int:
    """把历史数据里的高饱和颜色收敛到 V2 的克制色板。

    领域色、日程色都存在库里，光改代码不会生效。这里做一次幂等映射：
    只认下面这张旧值表，映射完再跑一次就是空操作，用户自己后来挑的颜色不受影响
    （除非他恰好又挑了老色板里的颜色）。
    """
    mapping = {
        "#3b82f6": "#4b41b5",
        "#6366f1": "#4b41b5",
        "#4f46e5": "#4b41b5",
        "#8b5cf6": "#4d545f",
        "#06b6d4": "#3e6152",
        "#0ea5e9": "#4d545f",
        "#ec4899": "#8b4239",
        "#f59e0b": "#9a7a3b",
        "#10b981": "#507a67",
        "#22c55e": "#3e6152",
        "#e11d48": "#8b4239",
        "#ef4444": "#8b4239",
        "#64748b": "#5e6672",
        "#94a3b8": "#8f97a3",
    }
    total = 0
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "domains" not in tables:
        return 0
    with engine.connect() as conn:
        for old, new in mapping.items():
            result = conn.execute(
                text("UPDATE domains SET color = :new WHERE lower(color) = :old"),
                {"new": new, "old": old},
            )
            total += result.rowcount or 0
        conn.commit()
    return total


def ensure_schema():
    Base.metadata.create_all(bind=engine)
    _ensure_columns()
    _migrate_spaces()
    _cleanup_orphan_events()
    _mute_legacy_colors()
    with engine.connect() as conn:
        conn.execute(
            text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
        )
        count = conn.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar()
        if not count:
            conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:v)"),
                {"v": SCHEMA_VERSION},
            )
        else:
            conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": SCHEMA_VERSION})
        conn.commit()
