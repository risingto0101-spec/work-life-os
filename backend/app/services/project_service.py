# -*- coding: utf-8 -*-
"""项目与目标服务（Phase 4）。

设计要点：
1. **进度只用真实数据算**：progress = 已完成任务 / 有效任务（不含已取消），
   不手工填百分比；任务没拆解时进度就是 0，并明确告诉用户"还没拆任务"。
2. **里程碑只负责"阶段节点"**：可以挂任务，完成情况由自己勾或由挂载任务全完成推导。
3. **长期目标不自动进每日任务**：本模块只提供拆解动作，是否排进日程由用户决定。
4. 删项目软删除，历史任务与复盘数据保留。
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional

from sqlalchemy import or_

from ..models import Domain, Milestone, Project, Task
from ..spaces import DEFAULT_SPACE, normalize_space

PROJECT_STATUS = {
    "active": ("进行中", "#4b41b5"),
    "paused": ("已暂停", "#9a7a3b"),
    "completed": ("已完成", "#507a67"),
    "archived": ("已归档", "#8f97a3"),
}

TASK_DONE = ("done",)
TASK_VOID = ("cancelled",)


def now() -> datetime:
    return datetime.now()


def _iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    return value.isoformat()


def _days_left(target: Optional[date]) -> Optional[int]:
    if not target:
        return None
    return (target - date.today()).days


# ---------------- 查询 ----------------


def get_project(db, project_id: str) -> Project:
    row = (
        db.query(Project)
        .filter(Project.id == project_id, Project.deleted_at.is_(None))
        .first()
    )
    if not row:
        raise ValueError("项目不存在（可能已被删除）")
    return row


def get_milestone(db, project: Project, milestone_id: str) -> Milestone:
    row = (
        db.query(Milestone)
        .filter(
            Milestone.id == milestone_id,
            Milestone.project_id == project.id,
            Milestone.deleted_at.is_(None),
        )
        .first()
    )
    if not row:
        raise ValueError("阶段/里程碑不存在")
    return row


def _tasks_of(db, project_ids: List[str]) -> Dict[str, List[Task]]:
    if not project_ids:
        return {}
    rows = (
        db.query(Task)
        .filter(Task.deleted_at.is_(None), Task.project_id.in_(project_ids))
        .all()
    )
    # 历史数据里可能残留跨空间挂靠的任务（老版本没拦）。这种任务不算进项目进度，
    # 否则一个 LifeOS 项目的完成度会被 WorkOS 的任务影响。
    space_of = {
        p.id: normalize_space(p.space)
        for p in db.query(Project).filter(Project.id.in_(project_ids)).all()
    }
    out: Dict[str, List[Task]] = {}
    for row in rows:
        if normalize_space(row.space) != space_of.get(row.project_id):
            continue
        out.setdefault(row.project_id, []).append(row)
    return out


def refresh_progress_cached(db, project_ids: List[str]) -> None:
    """任务增删改后刷新项目的缓存进度。

    payload 里的 percent 是实时算的；progress_cached 只是落库快照（排序/导出用）。
    两边必须同源，否则会出现"列表显示 40%、详情显示 60%"。
    """
    ids = [p for p in dict.fromkeys(project_ids) if p]
    if not ids:
        return
    projects = db.query(Project).filter(Project.id.in_(ids)).all()
    tasks_map = _tasks_of(db, ids)
    changed = False
    for proj in projects:
        percent = int(compute_progress(tasks_map.get(proj.id, [])).get("percent") or 0)
        if proj.progress_cached != percent:
            proj.progress_cached = percent
            changed = True
    if changed:
        db.commit()


def _milestones_of(db, project_ids: List[str]) -> Dict[str, List[Milestone]]:
    if not project_ids:
        return {}
    rows = (
        db.query(Milestone)
        .filter(Milestone.deleted_at.is_(None), Milestone.project_id.in_(project_ids))
        .order_by(Milestone.sort_order.asc(), Milestone.created_at.asc())
        .all()
    )
    out: Dict[str, List[Milestone]] = {}
    for row in rows:
        out.setdefault(row.project_id, []).append(row)
    return out


def compute_progress(tasks: List[Task]) -> dict:
    """真实进度：按任务条数算比例，同时给出按预计耗时的权重，取两者供参考。"""
    valid = [t for t in tasks if t.status not in TASK_VOID]
    done = [t for t in valid if t.status in TASK_DONE]
    total = len(valid)

    done_minutes = sum(t.estimated_duration or 0 for t in done)
    total_minutes = sum(t.estimated_duration or 0 for t in valid)

    by_status: Dict[str, int] = {}
    for t in valid:
        by_status[t.status] = by_status.get(t.status, 0) + 1

    percent = int(round(len(done) * 100.0 / total)) if total else 0
    if total_minutes > 0:
        percent_by_time = int(round(done_minutes * 100.0 / total_minutes))
    else:
        percent_by_time = percent

    return {
        "task_total": total,
        "task_done": len(done),
        "percent": percent,
        "percent_by_time": percent_by_time if total_minutes > 0 else None,
        "done_minutes": done_minutes,
        "total_minutes": total_minutes,
        "by_status": by_status,
        "has_tasks": total > 0,
    }


def project_payload(
    project: Project,
    domain: Optional[Domain],
    tasks: List[Task],
    milestones: List[Milestone],
) -> dict:
    label, color = PROJECT_STATUS.get(project.status, ("进行中", "#4b41b5"))
    progress = compute_progress(tasks)
    today = date.today()

    pending = [m for m in milestones if m.completed_at is None]
    next_milestone = None
    for m in pending:
        if m.due_date:
            next_milestone = m
            break
    if next_milestone is None and pending:
        next_milestone = pending[0]

    milestone_payload = []
    for m in milestones:
        related = [t for t in tasks if t.milestone_id == m.id and t.status not in TASK_VOID]
        related_done = [t for t in related if t.status in TASK_DONE]
        is_done = m.completed_at is not None
        milestone_payload.append(
            {
                "id": m.id,
                "name": m.name,
                "due_date": _iso(m.due_date),
                "completed_at": _iso(m.completed_at),
                "is_done": is_done,
                "is_overdue": bool(m.due_date and not is_done and m.due_date < today),
                "days_left": _days_left(m.due_date),
                "task_total": len(related),
                "task_done": len(related_done),
                "percent": int(round(len(related_done) * 100.0 / len(related))) if related else (100 if is_done else 0),
                "sort_order": m.sort_order,
            }
        )

    overdue_tasks = [t for t in tasks if t.status not in ("done", "cancelled") and t.due_date and t.due_date < datetime.combine(today, time.min)]

    return {
        "id": project.id,
        "name": project.name,
        "space": project.space or DEFAULT_SPACE,
        "domain_id": project.domain_id,
        "domain_name": domain.name if domain else None,
        "domain_color": domain.color if domain else None,
        "description": project.description,
        "goal": project.goal,
        "start_date": _iso(project.start_date),
        "due_date": _iso(project.due_date),
        "status": project.status,
        "status_label": label,
        "status_color": color,
        "progress": progress,
        "percent": progress["percent"],
        "milestones": milestone_payload,
        "milestone_total": len(milestone_payload),
        "milestone_done": len([m for m in milestone_payload if m["is_done"]]),
        "next_milestone": (
            {
                "id": next_milestone.id,
                "name": next_milestone.name,
                "due_date": _iso(next_milestone.due_date),
                "days_left": _days_left(next_milestone.due_date),
            }
            if next_milestone
            else None
        ),
        "days_left": _days_left(project.due_date),
        "is_overdue": bool(project.due_date and project.status == "active" and project.due_date < today),
        "overdue_tasks": len(overdue_tasks),
        "created_at": _iso(project.created_at),
        "updated_at": _iso(project.updated_at),
    }


def list_projects(
    db,
    status: Optional[str] = None,
    domain_id: Optional[str] = None,
    include_archived: bool = False,
    space: Optional[str] = None,
) -> List[dict]:
    query = db.query(Project).filter(Project.deleted_at.is_(None))
    if space:
        query = query.filter(Project.space == normalize_space(space))
    if status:
        if status not in PROJECT_STATUS:
            raise ValueError("未知项目状态")
        query = query.filter(Project.status == status)
    elif not include_archived:
        query = query.filter(Project.status != "archived")
    if domain_id:
        if domain_id == "none":
            query = query.filter(Project.domain_id.is_(None))
        else:
            query = query.filter(Project.domain_id == domain_id)

    projects = query.all()
    ids = [p.id for p in projects]
    tasks_map = _tasks_of(db, ids)
    milestone_map = _milestones_of(db, ids)
    domain_ids = {p.domain_id for p in projects if p.domain_id}
    domains = {}
    if domain_ids:
        for row in db.query(Domain).filter(Domain.id.in_(domain_ids)).all():
            domains[row.id] = row

    payload = [
        project_payload(p, domains.get(p.domain_id), tasks_map.get(p.id, []), milestone_map.get(p.id, []))
        for p in projects
    ]
    order = {"active": 0, "paused": 1, "completed": 2, "archived": 3}
    payload.sort(key=lambda x: (order.get(x["status"], 9), x["due_date"] or "9999-12-31"))
    return payload


def detail(db, project: Project) -> dict:
    data = project_payload(
        project,
        db.query(Domain).filter(Domain.id == project.domain_id).first() if project.domain_id else None,
        [t for t in _tasks_of(db, [project.id]).get(project.id, [])],
        _milestones_of(db, [project.id]).get(project.id, []),
    )

    tasks = _tasks_of(db, [project.id]).get(project.id, [])
    from . import task_service

    live = [t for t in tasks if t.status not in TASK_VOID]
    live.sort(key=lambda t: (t.status == "done", t.due_date or datetime.max, t.created_at))
    data["tasks"] = task_service.serialize_many(db, live)

    # 项目日历：只取关键日期（里程碑截止 + 任务截止），不展开到每天
    key_dates = []
    for m in data["milestones"]:
        if m["due_date"]:
            key_dates.append(
                {"date": m["due_date"], "title": m["name"], "kind": "milestone", "is_done": m["is_done"]}
            )
    for t in data["tasks"]:
        if t["due_date"]:
            key_dates.append(
                {
                    "date": (t["due_date"] or "")[:10],
                    "title": t["title"],
                    "kind": "task",
                    "is_done": t["status"] == "done",
                }
            )
    key_dates.sort(key=lambda x: x["date"])
    data["key_dates"] = key_dates[:60]

    # 按周分布的工作量（用于看项目节奏是否合理）
    weeks: Dict[str, dict] = {}
    for t in data["tasks"]:
        if not t["due_date"] or t["status"] in ("cancelled", "done"):
            continue
        d = date.fromisoformat(t["due_date"][:10])
        monday = d - timedelta(days=d.weekday())
        key = monday.isoformat()
        bucket = weeks.setdefault(key, {"week_start": key, "task_count": 0, "minutes": 0})
        bucket["task_count"] += 1
        bucket["minutes"] += t["estimated_duration"] or 0
    data["weekly_load"] = [weeks[k] for k in sorted(weeks.keys())]
    return data


# ---------------- 写操作 ----------------


def _clean_name(value: Optional[str]) -> str:
    text = (value or "").strip()
    if not text:
        raise ValueError("项目名称不能为空")
    if len(text) > 128:
        raise ValueError("项目名称不能超过 128 字")
    return text


def create_project(db, payload: dict) -> Project:
    name = _clean_name(payload.get("name"))
    domain_id = payload.get("domain_id") or None
    if domain_id:
        if not db.query(Domain).filter(Domain.id == domain_id, Domain.deleted_at.is_(None)).first():
            raise ValueError("所选领域不存在")

    start_date = payload.get("start_date")
    due_date = payload.get("due_date")
    if start_date and due_date and due_date < start_date:
        raise ValueError("截止日期不能早于开始日期")

    row = Project(
        name=name,
        space=normalize_space(payload.get("space")),
        domain_id=domain_id,
        description=(payload.get("description") or None),
        goal=(payload.get("goal") or None),
        start_date=start_date,
        due_date=due_date,
        status=payload.get("status") or "active",
    )
    if row.status not in PROJECT_STATUS:
        raise ValueError("未知项目状态")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_project(db, project: Project, payload: dict) -> Project:
    if "name" in payload and payload["name"] is not None:
        project.name = _clean_name(payload["name"])
    if "domain_id" in payload:
        value = payload["domain_id"] or None
        if value and not db.query(Domain).filter(Domain.id == value, Domain.deleted_at.is_(None)).first():
            raise ValueError("所选领域不存在")
        project.domain_id = value
    if "description" in payload:
        value = payload["description"]
        project.description = (str(value).strip() or None) if value is not None else None
    if "goal" in payload:
        value = payload["goal"]
        project.goal = (str(value).strip() or None) if value is not None else None
    if "start_date" in payload:
        project.start_date = payload["start_date"]
    if "due_date" in payload:
        project.due_date = payload["due_date"]
    if project.start_date and project.due_date and project.due_date < project.start_date:
        raise ValueError("截止日期不能早于开始日期")
    if "status" in payload and payload["status"]:
        if payload["status"] not in PROJECT_STATUS:
            raise ValueError("未知项目状态")
        project.status = payload["status"]
    db.commit()
    db.refresh(project)
    return project


def delete_project(db, project: Project) -> None:
    stamp = now()
    project.deleted_at = stamp
    # 里程碑跟着软删；任务只解除关联，绝不连带删除（历史数据要留着）
    db.query(Milestone).filter(
        Milestone.project_id == project.id, Milestone.deleted_at.is_(None)
    ).update({Milestone.deleted_at: stamp}, synchronize_session=False)
    db.query(Task).filter(
        Task.project_id == project.id, Task.deleted_at.is_(None)
    ).update({Task.project_id: None, Task.milestone_id: None}, synchronize_session=False)
    db.commit()


# ---------------- 里程碑 ----------------


def add_milestone(db, project: Project, payload: dict) -> Milestone:
    name = (payload.get("name") or "").strip()
    if not name:
        raise ValueError("阶段名称不能为空")
    if len(name) > 128:
        raise ValueError("阶段名称不能超过 128 字")
    sort_order = payload.get("sort_order")
    if sort_order is None:
        sort_order = (
            db.query(Milestone)
            .filter(Milestone.project_id == project.id, Milestone.deleted_at.is_(None))
            .count()
        )
    row = Milestone(
        project_id=project.id,
        name=name,
        due_date=payload.get("due_date"),
        sort_order=int(sort_order),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_milestone(db, project: Project, milestone_id: str, payload: dict) -> Milestone:
    row = get_milestone(db, project, milestone_id)
    if "name" in payload and payload["name"] is not None:
        name = str(payload["name"]).strip()
        if not name:
            raise ValueError("阶段名称不能为空")
        row.name = name
    if "due_date" in payload:
        row.due_date = payload["due_date"]
    if "sort_order" in payload and payload["sort_order"] is not None:
        row.sort_order = int(payload["sort_order"])
    if "is_done" in payload and payload["is_done"] is not None:
        row.completed_at = now() if payload["is_done"] else None
    db.commit()
    db.refresh(row)
    return row


def delete_milestone(db, project: Project, milestone_id: str) -> None:
    row = get_milestone(db, project, milestone_id)
    row.deleted_at = now()
    # 关联任务只解除里程碑，不删任务
    db.query(Task).filter(Task.milestone_id == row.id, Task.deleted_at.is_(None)).update(
        {Task.milestone_id: None}, synchronize_session=False
    )
    db.commit()


def reorder_milestones(db, project: Project, ids: List[str]) -> List[Milestone]:
    rows = (
        db.query(Milestone)
        .filter(Milestone.project_id == project.id, Milestone.deleted_at.is_(None))
        .all()
    )
    index = {rid: i for i, rid in enumerate(ids)}
    for row in rows:
        if row.id in index:
            row.sort_order = index[row.id]
    db.commit()
    return sorted(rows, key=lambda r: r.sort_order)
