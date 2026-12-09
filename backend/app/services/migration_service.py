# -*- coding: utf-8 -*-
"""空间批量迁移服务（Phase 7）。

四条不破的规则：
1. **不丢**：任务、子任务、日历块一件不少，只改归属，不改内容。
2. **不重**：已在目标空间的任务直接跳过；重复点迁移不会产生第二个日历块。
3. **不编造**：缺截止/执行时间就留空并标记，绝不代填、绝不反推。
4. **全成或全败**：整批在一个事务里落地，中途出错全部回滚，不留半迁移的脏状态。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from ..models import CalendarEvent, MigrationBatch, MigrationItem, Project, Task
from ..spaces import DEFAULT_SPACE, normalize_space, space_label

MAX_BATCH = 500
SKIP_STATUS = ("done", "cancelled")
SKIP_LABEL = {"done": "已完成", "cancelled": "已取消"}


def now() -> datetime:
    return datetime.now()


def _iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    return value.isoformat()


# ---------------- 预检 ----------------


def _load(db, task_ids: List[str]) -> Tuple[Dict[str, Task], Dict[str, List[CalendarEvent]]]:
    ids = [t for t in dict.fromkeys(task_ids) if t]
    tasks = {
        t.id: t
        for t in db.query(Task).filter(Task.id.in_(ids), Task.deleted_at.is_(None)).all()
    }
    events: Dict[str, List[CalendarEvent]] = {}
    if ids:
        rows = (
            db.query(CalendarEvent)
            .filter(
                CalendarEvent.task_id.in_(ids),
                CalendarEvent.deleted_at.is_(None),
            )
            .order_by(CalendarEvent.start.asc())
            .all()
        )
        for row in rows:
            events.setdefault(row.task_id, []).append(row)
    return tasks, events


def _target_conflicts(
    db, moving: List[Task], events: Dict[str, List[CalendarEvent]], to_space: str
) -> List[dict]:
    """目标空间同一时段已有别的安排——只提示，不阻断（沿用跨空间规则）。"""
    if not moving:
        return []
    windows = []
    own_event_ids = set()
    for task in moving:
        evs = events.get(task.id) or []
        for ev in evs:
            own_event_ids.add(ev.id)
        if not evs:
            continue
        windows.append((task, min(e.start for e in evs), max(e.end for e in evs)))
    if not windows:
        return []

    day_start = min(w[1] for w in windows)
    day_end = max(w[2] for w in windows)
    others = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.space == to_space,
            CalendarEvent.start < day_end,
            CalendarEvent.end > day_start,
        )
        .all()
    )
    others = [e for e in others if e.id not in own_event_ids]

    out = []
    for task, start, end in windows:
        hits = [e for e in others if e.start < end and e.end > start]
        if hits:
            out.append(
                {
                    "task_id": task.id,
                    "title": task.title,
                    "count": len(hits),
                    "sample": {
                        "title": hits[0].title,
                        "start": _iso(hits[0].start),
                        "end": _iso(hits[0].end),
                    },
                }
            )
    return out


def analyze(db, task_ids: List[str], to_space: str) -> dict:
    """只读分析：把选中的任务分成 可迁 / 跳过 / 需处理 / 阻断 四类。"""
    to_space = normalize_space(to_space)
    ids = [t for t in dict.fromkeys(task_ids) if t]
    if not ids:
        raise ValueError("请先选择要迁移的任务")
    if len(ids) > MAX_BATCH:
        raise ValueError("单次最多迁移 %d 条，请分批操作" % MAX_BATCH)

    tasks, events = _load(db, ids)
    project_ids = {t.project_id for t in tasks.values() if t.project_id}
    projects = {}
    if project_ids:
        projects = {
            p.id: p
            for p in db.query(Project).filter(Project.id.in_(list(project_ids))).all()
        }

    buckets = {"movable": [], "skipped": [], "need_fix": [], "blocked": []}
    missing_due: List[dict] = []
    missing_plan: List[dict] = []
    from_spaces = set()

    for tid in ids:
        task = tasks.get(tid)
        if not task:
            buckets["skipped"].append(
                {"task_id": tid, "title": None, "reason": "任务不存在或已删除"}
            )
            continue

        task_space = normalize_space(task.space)
        base = {"task_id": task.id, "title": task.title, "space": task_space}

        if task_space == to_space:
            buckets["skipped"].append(
                dict(base, reason="已经在「%s」，无需迁移" % space_label(to_space))
            )
            continue
        if task.status in SKIP_STATUS:
            buckets["skipped"].append(
                dict(base, reason="%s任务不迁移，历史统计保留在原空间" % SKIP_LABEL[task.status])
            )
            continue

        from_spaces.add(task_space)

        project = projects.get(task.project_id) if task.project_id else None
        if project and normalize_space(project.space) != to_space:
            buckets["need_fix"].append(
                dict(
                    base,
                    reason="挂靠的项目「%s」属于「%s」，请先取消项目关联再迁移"
                    % (project.name, space_label(project.space)),
                )
            )
            continue

        if task.planned_start and task.planned_end and task.planned_end <= task.planned_start:
            buckets["blocked"].append(
                dict(base, reason="执行时间不合法（结束早于开始），请先修正")
            )
            continue

        buckets["movable"].append(dict(base, event_count=len(events.get(task.id) or [])))
        if not task.due_date:
            missing_due.append(base)
        if not (task.planned_start and task.planned_end):
            missing_plan.append(base)

    if len(from_spaces) > 1:
        raise ValueError("一次只能迁移同一个空间的任务，请分两次操作")

    from_space = (
        from_spaces.pop()
        if from_spaces
        else (normalize_space(tasks[ids[0]].space) if ids and ids[0] in tasks else DEFAULT_SPACE)
    )

    moving = [tasks[b["task_id"]] for b in buckets["movable"]]
    conflicts = _target_conflicts(db, moving, events, to_space)

    return {
        "from_space": from_space,
        "to_space": to_space,
        "total": len(ids),
        "summary": {k: len(v) for k, v in buckets.items()},
        "buckets": buckets,
        "missing": {"due_date": missing_due, "planned": missing_plan},
        "conflicts": conflicts,
        "can_run": not buckets["blocked"],
        "event_count": sum(len(events.get(t.id) or []) for t in moving),
    }


# ---------------- 执行 ----------------


def _record(
    db, from_space: str, to_space: str, result: dict, message: Optional[str]
) -> MigrationBatch:
    """把一次执行落成批次 + 明细。这就是审计记录。"""
    batch = MigrationBatch(
        from_space=from_space,
        to_space=to_space,
        status=result.get("status", "success"),
        total=result.get("total", 0),
        moved=result.get("moved", 0),
        skipped=result.get("skipped", 0),
        failed=result.get("failed", 0),
        dry_run=1 if result.get("dry_run") else 0,
        message=message,
    )
    db.add(batch)
    # id 由 Column default 在 flush 时生成，不先 flush 拿不到 batch_id
    db.flush()
    for item in result.get("items", []):
        db.add(
            MigrationItem(
                batch_id=batch.id,
                task_id=item.get("task_id"),
                task_title=item.get("title"),
                from_space=item.get("from_space"),
                to_space=item.get("to_space"),
                event_ids=json.dumps(item.get("event_ids") or [], ensure_ascii=False),
                status=item.get("status", "moved"),
                reason=item.get("reason"),
            )
        )
    db.commit()
    db.refresh(batch)
    return batch


def run(db, task_ids: List[str], to_space: str, dry_run: bool = False) -> dict:
    """执行迁移。dry_run=True 时只算规模，一个字节都不写。"""
    plan = analyze(db, task_ids, to_space)
    if not plan["can_run"]:
        raise ValueError("有 %d 条任务存在数据问题，请先处理再迁移" % plan["summary"]["blocked"])

    moving = plan["buckets"]["movable"]
    if dry_run:
        return {
            "dry_run": True,
            "from_space": plan["from_space"],
            "to_space": plan["to_space"],
            "total": plan["total"],
            "task_count": len(moving),
            "event_count": plan["event_count"],
            "skipped": plan["summary"]["skipped"],
            "need_fix": plan["summary"]["need_fix"],
            "missing": plan["missing"],
            "conflicts": plan["conflicts"],
        }

    from_space = plan["from_space"]
    to_space = normalize_space(to_space)
    tasks, events = _load(db, [m["task_id"] for m in moving])
    items: List[dict] = []

    try:
        for meta in moving:
            task = tasks.get(meta["task_id"])
            if not task:
                continue
            origin = normalize_space(task.space)
            task.space = to_space
            related = events.get(task.id) or []
            for ev in related:
                # 只改归属，不动时间——事件不重建，task_id 仍是一对一
                ev.space = to_space
            items.append(
                {
                    "task_id": task.id,
                    "title": task.title,
                    "from_space": origin,
                    "to_space": to_space,
                    "event_ids": [e.id for e in related],
                    "status": "moved",
                }
            )
        for skipped in plan["buckets"]["skipped"]:
            items.append(dict(skipped, status="skipped", from_space=None, to_space=None))
        for fix in plan["buckets"]["need_fix"]:
            items.append(dict(fix, status="skipped", from_space=None, to_space=None))
        db.commit()
    except Exception as exc:  # 任何一条出事，整批作废
        db.rollback()
        failed = {
            "status": "failed",
            "total": plan["total"],
            "moved": 0,
            "skipped": plan["summary"]["skipped"] + plan["summary"]["need_fix"],
            "failed": len(moving),
            "items": [],
        }
        _record(db, from_space, to_space, failed, "迁移失败，已整批回滚：%s" % exc)
        raise ValueError("迁移失败，已整批回滚（%s）" % exc)

    result = {
        "status": "success",
        "total": plan["total"],
        "moved": len([i for i in items if i["status"] == "moved"]),
        "skipped": plan["summary"]["skipped"] + plan["summary"]["need_fix"],
        "failed": 0,
        "items": items,
    }
    batch = _record(db, from_space, to_space, result, None)

    return {
        "dry_run": False,
        "batch_id": batch.id,
        "from_space": from_space,
        "to_space": to_space,
        "moved": result["moved"],
        "skipped": result["skipped"],
        "event_count": plan["event_count"],
        "need_fix": plan["buckets"]["need_fix"],
        "missing": plan["missing"],
        "conflicts": plan["conflicts"],
        "message": "已迁移 %d 条任务到「%s」" % (result["moved"], space_label(to_space)),
    }


# ---------------- 查询与回滚 ----------------


def batch_payload(db, batch: MigrationBatch, with_items: bool = False) -> dict:
    data = {
        "id": batch.id,
        "from_space": batch.from_space,
        "to_space": batch.to_space,
        "from_label": space_label(batch.from_space),
        "to_label": space_label(batch.to_space),
        "status": batch.status,
        "status_label": {
            "success": "成功",
            "failed": "失败（已回滚）",
            "rolled_back": "已回滚",
        }.get(batch.status, batch.status),
        "total": batch.total,
        "moved": batch.moved,
        "skipped": batch.skipped,
        "failed": batch.failed,
        "dry_run": bool(batch.dry_run),
        "message": batch.message,
        "created_at": _iso(batch.created_at),
        "rolled_back_at": _iso(batch.rolled_back_at),
    }
    if with_items:
        rows = (
            db.query(MigrationItem)
            .filter(MigrationItem.batch_id == batch.id)
            .order_by(MigrationItem.created_at.asc())
            .all()
        )
        data["items"] = [
            {
                "task_id": r.task_id,
                "title": r.task_title,
                "from_space": r.from_space,
                "to_space": r.to_space,
                "status": r.status,
                "reason": r.reason,
                "event_count": len(json.loads(r.event_ids or "[]")),
            }
            for r in rows
        ]
    return data


def list_batches(db, limit: int = 20) -> List[dict]:
    rows = (
        db.query(MigrationBatch)
        .order_by(MigrationBatch.created_at.desc())
        .limit(limit)
        .all()
    )
    return [batch_payload(db, r) for r in rows]


def get_batch(db, batch_id: str) -> MigrationBatch:
    row = db.query(MigrationBatch).filter(MigrationBatch.id == batch_id).first()
    if not row:
        raise ValueError("迁移批次不存在")
    return row


def rollback(db, batch_id: str) -> dict:
    """按批次反向恢复归属。只动这一批实际改过、且当前仍在目标空间的任务。"""
    batch = get_batch(db, batch_id)
    if batch.status != "success":
        raise ValueError("只有成功的批次可以回滚")
    if batch.dry_run:
        raise ValueError("试运行批次没有实际改动，无需回滚")

    rows = (
        db.query(MigrationItem)
        .filter(MigrationItem.batch_id == batch.id, MigrationItem.status == "moved")
        .all()
    )
    restored = 0
    touched_events = 0
    skipped: List[dict] = []

    try:
        for row in rows:
            task = (
                db.query(Task)
                .filter(Task.id == row.task_id, Task.deleted_at.is_(None))
                .first()
            )
            if not task:
                skipped.append(
                    {"task_id": row.task_id, "title": row.task_title, "reason": "任务已删除"}
                )
                continue
            if normalize_space(task.space) != batch.to_space:
                skipped.append(
                    {
                        "task_id": row.task_id,
                        "title": row.task_title,
                        "reason": "任务已被手工移动，回滚会覆盖你的改动，已跳过",
                    }
                )
                continue
            task.space = batch.from_space
            restored += 1
            for eid in json.loads(row.event_ids or "[]"):
                ev = db.query(CalendarEvent).filter(CalendarEvent.id == eid).first()
                if ev and normalize_space(ev.space) == batch.to_space:
                    ev.space = batch.from_space
                    touched_events += 1
        batch.status = "rolled_back"
        batch.rolled_back_at = now()
        db.commit()
    except Exception as exc:
        db.rollback()
        raise ValueError("回滚失败，已保持不变：%s" % exc)

    return {
        "batch_id": batch.id,
        "restored": restored,
        "event_count": touched_events,
        "skipped": skipped,
        "message": "已回滚 %d 条任务到「%s」" % (restored, space_label(batch.from_space)),
    }
