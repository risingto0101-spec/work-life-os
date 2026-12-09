# -*- coding: utf-8 -*-
"""任务领域服务：状态机、字段校验、筛选、序列化。

设计原则：
1. 所有写操作都经过本模块，路由层只负责解析参数与包装错误。
2. 状态流转有明确的允许矩阵，非法流转抛出 ValueError（全局转成 code=40000 的中文提示）。
3. 软删除：deleted_at 非空即视为不存在；历史统计仍可追溯。
4. 时间统一用 naive 本地时间（与 models 约定一致）。
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional

from sqlalchemy import or_

from ..models import CalendarEvent, Domain, Milestone, Project, Subtask, Task
from ..spaces import DEFAULT_SPACE, normalize_space, space_label

# ---------------- 常量 ----------------

OPEN_STATUSES = ("inbox", "todo", "in_progress", "deferred")
ACTIVE_STATUSES = ("inbox", "todo", "in_progress")

STATUS_LABEL = {
    "inbox": "待整理",
    "todo": "待处理",
    "in_progress": "进行中",
    "done": "已完成",
    "deferred": "已延期",
    "cancelled": "已取消",
}

STATUS_ORDER = {
    "inbox": 0,
    "todo": 1,
    "in_progress": 2,
    "deferred": 3,
    "done": 4,
    "cancelled": 5,
}

# 列表默认排序用的状态权重：正在做的事排最前，其次待处理，最后才是待整理
SORT_STATUS_ORDER = {
    "in_progress": 0,
    "todo": 1,
    "inbox": 2,
    "deferred": 3,
    "done": 4,
    "cancelled": 5,
}

PRIORITIES = ("P0", "P1", "P2", "P3")
PRIORITY_LABEL = {"P0": "P0 最高", "P1": "P1 高", "P2": "P2 普通", "P3": "P3 低"}
PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

# 状态机：key -> 允许迁移到的状态集合
# 说明：允许 done → todo 重新打开、cancelled → todo 恢复，这些是真实使用中必然出现的操作。
TRANSITIONS = {
    "inbox": {"todo", "in_progress", "done", "deferred", "cancelled"},
    "todo": {"inbox", "in_progress", "done", "deferred", "cancelled"},
    "in_progress": {"todo", "done", "deferred", "cancelled"},
    "deferred": {"todo", "in_progress", "done", "cancelled"},
    "done": {"todo", "in_progress"},
    "cancelled": {"todo"},
}

QUADRANTS = {
    "q1": "重要且紧急",
    "q2": "重要不紧急",
    "q3": "紧急不重要",
    "q4": "不重要不紧急",
}


def now() -> datetime:
    return datetime.now()


def iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


# ---------------- 校验 ----------------


def assert_transition(current: str, target: str):
    if target not in STATUS_LABEL:
        raise ValueError("未知状态: " + str(target))
    if current == target:
        return
    allowed = TRANSITIONS.get(current, set())
    if target not in allowed:
        raise ValueError(
            "不能从「%s」直接变为「%s」。允许的下一步：%s"
            % (
                STATUS_LABEL.get(current, current),
                STATUS_LABEL.get(target, target),
                "、".join(STATUS_LABEL[s] for s in sorted(allowed, key=lambda s: STATUS_ORDER[s]))
                or "无",
            )
        )


def normalize_priority(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip().upper()
    if text not in PRIORITIES:
        raise ValueError("优先级只能是 P0 / P1 / P2 / P3")
    return text


def _clamp_duration(value) -> Optional[int]:
    if value is None:
        return None
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ValueError("耗时必须是整数分钟")
    if minutes < 0:
        raise ValueError("耗时不能为负数")
    if minutes > 24 * 60:
        raise ValueError("单项任务耗时不能超过 24 小时（1440 分钟）")
    return minutes


def quadrant_of(task: Task) -> Optional[str]:
    """象限以显式字段为准；老数据回落到 urgency/importance 推导。"""
    if task.quadrant in QUADRANTS:
        return task.quadrant
    if not task.urgency and not task.importance:
        return None
    if task.urgency and task.importance:
        return "q1"
    if task.importance:
        return "q2"
    return "q3"


def quadrant_from_flags(urgency, importance) -> Optional[str]:
    """只有 0/1 两个标志时只能推导出 q1/q2/q3，q4 必须由显式象限指定。"""
    if not urgency and not importance:
        return None
    if urgency and importance:
        return "q1"
    if importance:
        return "q2"
    return "q3"


def quadrant_flags(quadrant: Optional[str]):
    """四象限 -> (urgency, importance)。"""
    mapping = {"q1": (1, 1), "q2": (0, 1), "q3": (1, 0), "q4": (0, 0)}
    if quadrant is None:
        return (0, 0)
    if quadrant not in mapping:
        raise ValueError("四象限只能是 q1 / q2 / q3 / q4")
    return mapping[quadrant]


# ---------------- 序列化 ----------------


def _due_bucket(task: Task, today: date) -> str:
    if not task.due_date:
        return "none"
    due = task.due_date
    if isinstance(due, datetime):
        due_day = due.date()
    else:
        due_day = due
    if task.status in OPEN_STATUSES and task.due_date < datetime.combine(today, time.min):
        return "overdue"
    if due_day == today:
        return "today"
    if due_day == today + timedelta(days=1):
        return "tomorrow"
    if due_day <= today + timedelta(days=7):
        return "this_week"
    return "later"


def _missing_time(task: Task) -> List[str]:
    """任务缺哪些时间。只做标记，绝不代填——缺时间不等于该编一个时间。"""
    missing = []
    if not task.due_date:
        missing.append("due_date")
    if not (task.planned_start and task.planned_end):
        missing.append("planned")
    return missing


def task_payload(
    task: Task,
    domains: Optional[Dict[str, Domain]] = None,
    projects: Optional[Dict[str, Project]] = None,
    subtasks: Optional[List[Subtask]] = None,
) -> dict:
    domain = domains.get(task.domain_id) if domains else None
    project = projects.get(task.project_id) if projects else None
    subs = subtasks if subtasks is not None else []
    live_subs = [s for s in subs if s.deleted_at is None]
    today = date.today()
    return {
        "id": task.id,
        "title": task.title,
        "space": task.space or DEFAULT_SPACE,
        "description": task.description,
        "status": task.status,
        "status_label": STATUS_LABEL.get(task.status, task.status),
        "priority": task.priority,
        "priority_label": PRIORITY_LABEL.get(task.priority, task.priority),
        "urgency": task.urgency or 0,
        "importance": task.importance or 0,
        "quadrant": quadrant_of(task),
        "missing_time": _missing_time(task),
        "quadrant_label": QUADRANTS.get(quadrant_of(task) or "", "未分类"),
        "domain_id": task.domain_id,
        "domain_name": domain.name if domain else None,
        "domain_color": domain.color if domain else None,
        "project_id": task.project_id,
        "project_name": project.name if project else None,
        "milestone_id": task.milestone_id,
        "estimated_duration": task.estimated_duration,
        "actual_duration": task.actual_duration,
        "due_date": iso(task.due_date),
        "planned_start": iso(task.planned_start),
        "planned_end": iso(task.planned_end),
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
        "completed_at": iso(task.completed_at),
        "deferred_from": iso(task.deferred_from),
        "defer_count": task.defer_count or 0,
        "defer_reason": task.defer_reason,
        "last_deferred_at": iso(task.last_deferred_at),
        "source": task.source,
        "repeat_rule": task.repeat_rule,
        "subtask_total": len(live_subs),
        "subtask_done": sum(1 for s in live_subs if s.is_done),
        "subtasks": [
            {
                "id": s.id,
                "title": s.title,
                "is_done": bool(s.is_done),
                "sort_order": s.sort_order,
            }
            for s in sorted(live_subs, key=lambda x: (x.sort_order, x.created_at))
        ],
        "is_overdue": _due_bucket(task, today) == "overdue",
        "due_bucket": _due_bucket(task, today),
    }


def attach_relations(db, tasks: List[Task]):
    """批量取领域/项目/子任务，避免 N+1 查询。"""
    domain_ids = {t.domain_id for t in tasks if t.domain_id}
    project_ids = {t.project_id for t in tasks if t.project_id}
    domains = {}
    projects = {}
    subtasks_map = {}
    if domain_ids:
        for row in db.query(Domain).filter(Domain.id.in_(domain_ids)).all():
            domains[row.id] = row
    if project_ids:
        for row in db.query(Project).filter(Project.id.in_(project_ids)).all():
            projects[row.id] = row
    ids = [t.id for t in tasks]
    if ids:
        for row in (
            db.query(Subtask)
            .filter(Subtask.task_id.in_(ids), Subtask.deleted_at.is_(None))
            .all()
        ):
            subtasks_map.setdefault(row.task_id, []).append(row)
    return domains, projects, subtasks_map


def serialize_many(db, tasks: List[Task]) -> List[dict]:
    domains, projects, subtasks_map = attach_relations(db, tasks)
    return [
        task_payload(t, domains, projects, subtasks_map.get(t.id, []))
        for t in tasks
    ]


def serialize_one(db, task: Task) -> dict:
    return serialize_many(db, [task])[0]


# ---------------- 查询 ----------------


def base_query(db):
    return db.query(Task).filter(Task.deleted_at.is_(None))


def get_task(db, task_id: str) -> Task:
    task = (
        db.query(Task)
        .filter(Task.id == task_id, Task.deleted_at.is_(None))
        .first()
    )
    if not task:
        raise ValueError("任务不存在（可能已被删除）")
    return task


def _sort_key(task: Task):
    priority = PRIORITY_ORDER.get(task.priority, 9)
    status = SORT_STATUS_ORDER.get(task.status, 9)
    if task.due_date:
        due_rank = (0, task.due_date)
    else:
        due_rank = (1, datetime.max)
    return (status, due_rank, priority, task.created_at)


def list_tasks(
    db,
    statuses: Optional[List[str]] = None,
    domain_id: Optional[str] = None,
    project_id: Optional[str] = None,
    priorities: Optional[List[str]] = None,
    quadrant: Optional[str] = None,
    search: Optional[str] = None,
    due_before: Optional[datetime] = None,
    due_after: Optional[datetime] = None,
    overdue_only: bool = False,
    sort: str = "smart",
    limit: int = 500,
    offset: int = 0,
    space: Optional[str] = None,
):
    query = base_query(db)
    if space:
        query = query.filter(Task.space == normalize_space(space))
    if statuses:
        unknown = [s for s in statuses if s not in STATUS_LABEL]
        if unknown:
            raise ValueError("未知状态: " + "、".join(unknown))
        query = query.filter(Task.status.in_(statuses))
    if domain_id:
        if domain_id == "none":
            query = query.filter(Task.domain_id.is_(None))
        else:
            query = query.filter(Task.domain_id == domain_id)
    if project_id:
        if project_id == "none":
            query = query.filter(Task.project_id.is_(None))
        else:
            query = query.filter(Task.project_id == project_id)
    if priorities:
        clean = [normalize_priority(p) for p in priorities]
        query = query.filter(Task.priority.in_(clean))
    if quadrant:
        if quadrant == "none":
            query = query.filter(Task.quadrant.is_(None))
        elif quadrant in QUADRANTS:
            query = query.filter(Task.quadrant == quadrant)
        else:
            raise ValueError("四象限只能是 q1 / q2 / q3 / q4 / none")
    if search:
        like = "%" + search.strip() + "%"
        query = query.filter(or_(Task.title.like(like), Task.description.like(like)))
    if due_before:
        query = query.filter(Task.due_date.isnot(None), Task.due_date <= due_before)
    if due_after:
        query = query.filter(Task.due_date.isnot(None), Task.due_date >= due_after)
    if overdue_only:
        query = query.filter(
            Task.due_date.isnot(None),
            Task.due_date < datetime.combine(date.today(), time.min),
            Task.status.in_(OPEN_STATUSES),
        )

    total = query.count()
    rows = query.all()

    if sort == "due":
        rows.sort(key=lambda t: (t.due_date is None, t.due_date or datetime.max))
    elif sort == "priority":
        rows.sort(key=lambda t: (PRIORITY_ORDER.get(t.priority, 9), t.created_at))
    elif sort == "created":
        rows.sort(key=lambda t: t.created_at, reverse=True)
    elif sort == "updated":
        rows.sort(key=lambda t: t.updated_at, reverse=True)
    else:
        rows.sort(key=_sort_key)

    window = rows[offset : offset + limit]
    return serialize_many(db, window), total


def stats(db, max_core: int = 3, space: Optional[str] = None) -> dict:
    query = base_query(db)
    if space:
        query = query.filter(Task.space == normalize_space(space))
    tasks = query.all()
    today = date.today()
    today_start = datetime.combine(today, time.min)
    tomorrow_start = today_start + timedelta(days=1)

    by_status = {key: 0 for key in STATUS_LABEL}
    overdue = 0
    today_due = 0
    completed_today = 0
    quadrant_counts = {"q1": 0, "q2": 0, "q3": 0, "q4": 0, "none": 0}
    deferred_total = 0

    for t in tasks:
        by_status[t.status] = by_status.get(t.status, 0) + 1
        quadrant_counts[quadrant_of(t) or "none"] += 1
        deferred_total += t.defer_count or 0
        if t.status in OPEN_STATUSES and t.due_date and t.due_date < today_start:
            overdue += 1
        if t.status in OPEN_STATUSES and t.due_date and today_start <= t.due_date < tomorrow_start:
            today_due += 1
        if t.status == "done" and t.completed_at and today_start <= t.completed_at < tomorrow_start:
            completed_today += 1

    open_total = sum(by_status.get(s, 0) for s in OPEN_STATUSES)
    return {
        "by_status": by_status,
        "quadrants": quadrant_counts,
        "open_total": open_total,
        "overdue": overdue,
        "today_due": today_due,
        "completed_today": completed_today,
        "deferred_total": deferred_total,
        "inbox": by_status.get("inbox", 0),
        "max_core_tasks": max_core,
        # 计划过载提示：今天到期 + 进行中的任务数超过个人规则里的核心任务上限
        "core_overload": (today_due + by_status.get("in_progress", 0)) > max_core,
    }


# ---------------- 写操作 ----------------


def create_task(db, payload: dict) -> Task:
    title = (payload.get("title") or "").strip()
    if not title:
        raise ValueError("任务标题不能为空")
    if len(title) > 200:
        raise ValueError("任务标题不能超过 200 字")

    status = payload.get("status") or "inbox"
    if status not in STATUS_LABEL:
        raise ValueError("未知状态: " + str(status))

    task = Task(
        title=title,
        space=normalize_space(payload.get("space")),
        description=(payload.get("description") or None),
        domain_id=payload.get("domain_id") or None,
        project_id=payload.get("project_id") or None,
        milestone_id=payload.get("milestone_id") or None,
        priority=normalize_priority(payload.get("priority")) or "P2",
        estimated_duration=_clamp_duration(payload.get("estimated_duration")),
        due_date=payload.get("due_date"),
        planned_start=payload.get("planned_start"),
        planned_end=payload.get("planned_end"),
        status=status,
        source=payload.get("source") or "quick",
        repeat_rule=payload.get("repeat_rule"),
    )

    quadrant = payload.get("quadrant")
    if quadrant is not None:
        urgency, importance = quadrant_flags(quadrant)
        task.quadrant = quadrant
        task.urgency = urgency
        task.importance = importance
    else:
        task.urgency = 1 if payload.get("urgency") else 0
        task.importance = 1 if payload.get("importance") else 0
        task.quadrant = quadrant_from_flags(task.urgency, task.importance)

    if status == "in_progress":
        pass
    if status == "done":
        task.completed_at = now()

    _validate_relations(
        db, task.domain_id, task.project_id, space=task.space, milestone_id=task.milestone_id
    )
    _validate_time_window(task)

    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _validate_relations(db, domain_id, project_id, space=None, milestone_id=None):
    """挂靠校验：不只查存在，还要查「空间一致」和「阶段属于该项目」。

    跨空间挂靠是最隐蔽的泄漏——任务在 LifeOS 里，项目名却来自 WorkOS，
    进度统计也会把两边混在一起。这里直接拦掉，并说明该怎么处理。
    """
    if domain_id:
        exists = (
            db.query(Domain)
            .filter(Domain.id == domain_id, Domain.deleted_at.is_(None))
            .first()
        )
        if not exists:
            raise ValueError("所选领域不存在")

    project = None
    if project_id:
        project = (
            db.query(Project)
            .filter(Project.id == project_id, Project.deleted_at.is_(None))
            .first()
        )
        if not project:
            raise ValueError("所选项目不存在")
        if space:
            project_space = normalize_space(project.space)
            task_space = normalize_space(space)
            if project_space != task_space:
                raise ValueError(
                    "这个项目属于「%s」，不能挂到「%s」的任务上；请先切换空间或换个项目"
                    % (space_label(project_space), space_label(task_space))
                )

    if milestone_id:
        if not project:
            raise ValueError("选了阶段就必须先选项目")
        milestone = (
            db.query(Milestone)
            .filter(
                Milestone.id == milestone_id,
                Milestone.project_id == project.id,
                Milestone.deleted_at.is_(None),
            )
            .first()
        )
        if not milestone:
            raise ValueError("所选阶段不属于这个项目")


def _validate_time_window(task):
    if task.planned_start and task.planned_end and task.planned_end <= task.planned_start:
        raise ValueError("计划结束时间必须晚于开始时间")


UPDATABLE_FIELDS = (
    "title",
    "description",
    "domain_id",
    "project_id",
    "milestone_id",
    "priority",
    "estimated_duration",
    "due_date",
    "planned_start",
    "planned_end",
    "status",
    "repeat_rule",
    "source",
)


def update_task(db, task: Task, payload: dict) -> Task:
    if "status" in payload and payload["status"] is not None:
        target = payload["status"]
        assert_transition(task.status, target)
        apply_status(task, target)

    if "title" in payload and payload["title"] is not None:
        title = str(payload["title"]).strip()
        if not title:
            raise ValueError("任务标题不能为空")
        if len(title) > 200:
            raise ValueError("任务标题不能超过 200 字")
        task.title = title

    if "description" in payload:
        value = payload["description"]
        task.description = (str(value).strip() or None) if value is not None else None

    if "domain_id" in payload:
        task.domain_id = payload["domain_id"] or None
    old_project_id = task.project_id
    if "project_id" in payload:
        task.project_id = payload["project_id"] or None
        if not task.project_id:
            task.milestone_id = None
    if "milestone_id" in payload:
        task.milestone_id = payload["milestone_id"] or None

    if "priority" in payload and payload["priority"] is not None:
        task.priority = normalize_priority(payload["priority"])

    if "estimated_duration" in payload:
        task.estimated_duration = _clamp_duration(payload["estimated_duration"])

    if "actual_duration" in payload:
        task.actual_duration = _clamp_duration(payload["actual_duration"])

    for field in ("due_date", "planned_start", "planned_end"):
        if field in payload:
            setattr(task, field, payload[field])

    if "repeat_rule" in payload:
        task.repeat_rule = payload["repeat_rule"]

    space_changed = False
    if "space" in payload and payload["space"]:
        target_space = normalize_space(payload["space"])
        if target_space != (task.space or DEFAULT_SPACE):
            # 跨空间不承接项目：否则任务会把另一个空间的项目名带过来
            if task.project_id:
                proj = db.query(Project).filter(Project.id == task.project_id).first()
                if proj and normalize_space(proj.space) != target_space:
                    raise ValueError(
                        "这个任务挂在「%s」的项目下，先取消项目关联再换空间" % space_label(proj.space)
                    )
            task.space = target_space
            space_changed = True

    if "quadrant" in payload:
        value = payload["quadrant"]
        if value is None:
            task.quadrant = None
            task.urgency = 0
            task.importance = 0
        else:
            urgency, importance = quadrant_flags(value)
            task.quadrant = value
            task.urgency = urgency
            task.importance = importance
    elif "urgency" in payload or "importance" in payload:
        if payload.get("urgency") is not None:
            task.urgency = 1 if payload["urgency"] else 0
        if payload.get("importance") is not None:
            task.importance = 1 if payload["importance"] else 0
        task.quadrant = quadrant_from_flags(task.urgency, task.importance)

    _validate_relations(
        db, task.domain_id, task.project_id, space=task.space, milestone_id=task.milestone_id
    )
    _validate_time_window(task)

    db.commit()
    db.refresh(task)

    if space_changed:
        # 任务换了空间，它对应的日历块也得跟着走，否则会在另一个空间里露出来
        from . import calendar_service

        calendar_service.sync_from_task(db, task)
        db.refresh(task)

    # 换了项目：新旧两边的进度缓存都要重算，否则旧项目会挂着一条不属于它的任务
    if old_project_id != task.project_id:
        from . import project_service

        project_service.refresh_progress_cached(db, [old_project_id, task.project_id])
    return task


def apply_status(task: Task, target: str):
    """只改状态与相关时间戳，不做校验（调用方负责先 assert_transition）。"""
    if target == "done":
        task.status = "done"
        task.completed_at = task.completed_at or now()
    elif target == "in_progress":
        task.status = "in_progress"
        task.completed_at = None
    else:
        task.status = target
        if target in ("todo", "inbox"):
            task.completed_at = None


def complete_task(db, task: Task, actual_minutes=None) -> Task:
    if task.status == "done":
        raise ValueError("任务已经是完成状态")
    assert_transition(task.status, "done")
    apply_status(task, "done")
    if actual_minutes is not None:
        task.actual_duration = _clamp_duration(actual_minutes)
    db.commit()
    db.refresh(task)
    return task


def start_task(db, task: Task) -> Task:
    assert_transition(task.status, "in_progress")
    apply_status(task, "in_progress")
    db.commit()
    db.refresh(task)
    return task


def defer_task(db, task: Task, new_due=None, reason=None) -> Task:
    if task.status == "done":
        raise ValueError("已完成的任务不能延期，请先重新打开")
    assert_transition(task.status, "deferred")
    task.deferred_from = task.planned_start or task.due_date or now()
    task.status = "deferred"
    task.defer_count = (task.defer_count or 0) + 1
    task.last_deferred_at = now()
    if reason is not None:
        task.defer_reason = str(reason).strip() or None
    if new_due is not None:
        task.due_date = new_due
    db.commit()
    db.refresh(task)
    return task


def cancel_task(db, task: Task) -> Task:
    assert_transition(task.status, "cancelled")
    apply_status(task, "cancelled")
    db.commit()
    db.refresh(task)
    return task


def delete_task(db, task: Task) -> None:
    """软删除任务，连同子任务与排期块一起走。

    日历块留着不删的话，日历上会挂着一块点不开、也删不掉的「幽灵日程」。
    """
    stamp = now()
    task.deleted_at = stamp
    db.query(Subtask).filter(
        Subtask.task_id == task.id, Subtask.deleted_at.is_(None)
    ).update({Subtask.deleted_at: stamp}, synchronize_session=False)
    db.query(CalendarEvent).filter(
        CalendarEvent.task_id == task.id, CalendarEvent.deleted_at.is_(None)
    ).update({CalendarEvent.deleted_at: stamp}, synchronize_session=False)
    db.commit()


# ---------------- 子任务 ----------------


def add_subtask(db, task: Task, title: str, sort_order: Optional[int] = None) -> Subtask:
    text = (title or "").strip()
    if not text:
        raise ValueError("子任务标题不能为空")
    if len(text) > 200:
        raise ValueError("子任务标题不能超过 200 字")
    if sort_order is None:
        count = (
            db.query(Subtask)
            .filter(Subtask.task_id == task.id, Subtask.deleted_at.is_(None))
            .count()
        )
        sort_order = count
    row = Subtask(task_id=task.id, title=text, sort_order=sort_order)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_subtask(db, task: Task, subtask_id: str) -> Subtask:
    row = (
        db.query(Subtask)
        .filter(
            Subtask.id == subtask_id,
            Subtask.task_id == task.id,
            Subtask.deleted_at.is_(None),
        )
        .first()
    )
    if not row:
        raise ValueError("子任务不存在")
    return row


def update_subtask(db, task: Task, subtask_id: str, payload: dict) -> Subtask:
    row = get_subtask(db, task, subtask_id)
    if "title" in payload and payload["title"] is not None:
        title = str(payload["title"]).strip()
        if not title:
            raise ValueError("子任务标题不能为空")
        row.title = title
    if "is_done" in payload and payload["is_done"] is not None:
        row.is_done = bool(payload["is_done"])
    if "sort_order" in payload and payload["sort_order"] is not None:
        row.sort_order = int(payload["sort_order"])
    db.commit()
    db.refresh(row)
    return row


def delete_subtask(db, task: Task, subtask_id: str) -> None:
    row = get_subtask(db, task, subtask_id)
    row.deleted_at = now()
    db.commit()


# ---------------- 实际耗时 ----------------


def add_time_entry(db, task: Task, minutes=None, start=None, end=None) -> Task:
    if minutes is None and start and end:
        if end <= start:
            raise ValueError("结束时间必须晚于开始时间")
        minutes = int(round((end - start).total_seconds() / 60.0))
    if minutes is None:
        raise ValueError("请提供 minutes 或 start+end")
    delta = _clamp_duration(minutes)
    task.actual_duration = (task.actual_duration or 0) + delta
    db.commit()
    db.refresh(task)
    return task


def bulk_action(db, ids: List[str], action: str, value: Optional[dict] = None) -> dict:
    value = value or {}
    if not ids:
        raise ValueError("请至少选择一项任务")
    tasks = [
        t
        for t in db.query(Task)
        .filter(Task.id.in_(ids), Task.deleted_at.is_(None))
        .all()
    ]
    if not tasks:
        raise ValueError("选中的任务不存在或已删除")

    ok, failed = 0, []
    for task in tasks:
        try:
            if action == "complete":
                complete_task(db, task)
            elif action == "start":
                start_task(db, task)
            elif action == "cancel":
                cancel_task(db, task)
            elif action == "defer":
                defer_task(db, task, value.get("new_due"), value.get("reason"))
            elif action == "delete":
                delete_task(db, task)
            elif action == "status":
                target = value.get("status")
                assert_transition(task.status, target)
                apply_status(task, target)
                db.commit()
            else:
                raise ValueError("未知批量操作: " + str(action))
            ok += 1
        except ValueError as exc:
            failed.append({"id": task.id, "title": task.title, "reason": str(exc)})
    return {"ok": ok, "failed": failed}
