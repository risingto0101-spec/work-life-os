# -*- coding: utf-8 -*-
"""Dashboard 数据聚合（只返回真实数据，无假占位）。"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from .deps import current_space
from ..models import Domain, Task
from ..services import task_service
from ..services.settings_service import get_all_settings, load_secrets

router = APIRouter(tags=["dashboard"])

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


@router.get("/dashboard/summary")
def summary(db: Session = Depends(get_db), space: str = Depends(current_space)):
    conf = get_all_settings(db)
    today = date.today()
    weekday = today.weekday()
    workdays = conf.get("work", {}).get("workdays", [0, 1, 2, 3, 4])
    is_workday = weekday in workdays

    domain_count = db.query(Domain).filter(Domain.deleted_at.is_(None)).count()

    planning = conf.get("planning", {}) or {}
    max_core = int(planning.get("max_core_tasks") or 3)
    task_stats = task_service.stats(db, max_core=max_core, space=space)

    # 今天要看的任务：今天到期的未完成 + 进行中的，按紧迫度排序，最多 8 条
    today_start = datetime.combine(today, time.min)
    tomorrow_start = today_start + timedelta(days=1)
    today_tasks = (
        db.query(Task)
        .filter(
            Task.deleted_at.is_(None),
            Task.status.in_(task_service.OPEN_STATUSES),
            Task.space == space,
        )
        .filter(
            (Task.due_date.isnot(None) & (Task.due_date < tomorrow_start))
            | (Task.status == "in_progress")
            | (Task.status == "inbox")
        )
        .order_by(Task.due_date.is_(None), Task.due_date.asc(), Task.created_at.desc())
        .limit(200)
        .all()
    )
    payload = task_service.serialize_many(db, today_tasks)
    payload.sort(
        key=lambda t: (
            0 if t["is_overdue"] else 1 if t["due_bucket"] == "today" else 2,
            task_service.PRIORITY_ORDER.get(t["priority"], 9),
        )
    )

    schedule = conf.get("schedule", {})
    rules = [r for r in (conf.get("rules") or []) if r.get("enabled")]
    secrets = load_secrets()

    # 今日真实日程（Phase 3）：时间轴、负荷、冲突都来自 calendar_events
    from ..services import calendar_service

    day_events = calendar_service.list_events(
        db, today_start, tomorrow_start, calendar_service._spaces_for(space)
    )
    events_payload, conflicts = calendar_service.serialize_events(db, day_events, space)
    own_events = [
        e
        for e in day_events
        if calendar_service._visible_in(calendar_service._ev_space(e), space)
    ]
    load = calendar_service.day_load(own_events, today, schedule, workdays)

    return {
        "code": 0,
        "data": {
            "today": today.isoformat(),
            "weekday": WEEKDAY_CN[weekday],
            "is_workday": is_workday,
            "greeting_name": conf.get("profile", {}).get("name") or "我",
            "counts": {
                "domains": domain_count,
                "open_tasks": task_stats["open_total"],
                "active_rules": len(rules),
                "inbox": task_stats["inbox"],
                "overdue": task_stats["overdue"],
                "today_due": task_stats["today_due"],
                "completed_today": task_stats["completed_today"],
            },
            "tasks": payload[:8],
            "core_overload": task_stats["core_overload"],
            "schedule": schedule,
            "planning": planning,
            "calendar": {
                "events": events_payload,
                "conflicts": conflicts,
                "load": load,
                "is_overloaded": load["ratio"] > int(planning.get("load_ratio") or 80),
                "has_template": any(e["source"] == "template" for e in events_payload),
            },
            "ai": {
                "enabled": bool(conf.get("ai", {}).get("enabled", True)),
                "configured": bool(secrets.get("api_key")),
                "model": conf.get("ai", {}).get("model"),
            },
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        },
        "message": "ok",
    }
