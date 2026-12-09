# -*- coding: utf-8 -*-
"""日历与时间规划接口。

两条规则：
1. **冲突不静默**：与「本空间」已有安排重叠时，返回 code=40901 + 冲突清单，**不写入**，
   由前端确认后带 force=true 再来一次。
2. **跨空间只提示**：与另一个空间的安排重叠是允许的（产品规则），接口不拦截，
   只在响应里给 `cross_space` 提示；另一空间的块在返回时已被替换成「该时间段已被占用」。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import calendar_service as svc
from ..services import task_service
from ..services.settings_service import get_setting
from .deps import current_space

router = APIRouter(tags=["calendar"])


# ---------------- 入参 ----------------


class EventIn(BaseModel):
    title: Optional[str] = None
    start: datetime
    end: datetime
    event_type: Optional[str] = "other"
    is_fixed: Optional[bool] = False
    buffer_minutes: Optional[int] = 0
    note: Optional[str] = None
    domain_id: Optional[str] = None
    force: Optional[bool] = False
    space: Optional[str] = None


class EventPatch(BaseModel):
    title: Optional[str] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    event_type: Optional[str] = None
    is_fixed: Optional[bool] = None
    buffer_minutes: Optional[int] = None
    note: Optional[str] = None
    domain_id: Optional[str] = None
    force: Optional[bool] = False


class ScheduleTaskIn(BaseModel):
    task_id: str
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    duration: Optional[int] = None
    buffer_minutes: Optional[int] = None
    auto_date: Optional[date] = None
    force: Optional[bool] = False
    event_type: Optional[str] = None


class TaskRefIn(BaseModel):
    task_id: str


class TemplateIn(BaseModel):
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    overwrite: Optional[bool] = False


def _ctx(db):
    schedule = get_setting(db, "schedule", {}) or {}
    workdays = svc.workdays_of(get_setting(db, "work", {}) or {})
    planning = get_setting(db, "planning", {}) or {}
    return schedule, workdays, planning


def _conflict_response(conflicts: List[dict], message: str, cross_space: Optional[List[dict]] = None):
    return {
        "code": 40901,
        "data": {
            "conflicts": conflicts,
            "cross_space": cross_space or [],
            "requires_confirm": True,
        },
        "message": message,
    }


def _cross_space_note(cross_space: List[dict]) -> str:
    if not cross_space:
        return ""
    return "（与另一空间的 %d 个安排重叠，已标注占用）" % len(cross_space)


# ---------------- 视图 ----------------


@router.get("/calendar/day")
def day_view(
    date_str: Optional[str] = Query(None, alias="date"),
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    day = date.fromisoformat(date_str) if date_str else date.today()
    schedule, workdays, planning = _ctx(db)
    data = svc.day_detail(
        db, day, schedule, workdays, max_core=int(planning.get("max_core_tasks") or 3), space=space
    )
    data["planning"] = {
        "load_ratio": int(planning.get("load_ratio") or 80),
        "buffer_minutes": int(planning.get("buffer_minutes") or 10),
    }
    data["is_overloaded"] = data["load"]["ratio"] > int(planning.get("load_ratio") or 80)
    return {"code": 0, "data": data, "message": "ok"}


@router.get("/calendar/week")
def week_view(
    start: Optional[str] = None,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    if start:
        start_day = date.fromisoformat(start)
    else:
        today = date.today()
        start_day = today - timedelta(days=today.weekday())
    schedule, workdays, planning = _ctx(db)
    data = svc.week_detail(db, start_day, schedule, workdays, space=space)
    data["planning"] = {
        "load_ratio": int(planning.get("load_ratio") or 80),
        "buffer_minutes": int(planning.get("buffer_minutes") or 10),
    }
    return {"code": 0, "data": data, "message": "ok"}


@router.get("/calendar/month")
def month_view(
    year: Optional[int] = None,
    month: Optional[int] = None,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    today = date.today()
    schedule, workdays, planning = _ctx(db)
    data = svc.month_detail(
        db, year or today.year, month or today.month, schedule, workdays, space=space
    )
    data["planning"] = {"load_ratio": int(planning.get("load_ratio") or 80)}
    return {"code": 0, "data": data, "message": "ok"}


@router.get("/calendar/events")
def list_events(
    start: datetime, end: datetime, db: Session = Depends(get_db), space: str = Depends(current_space)
):
    start, end = svc.range_bounds(start, end)
    events = svc.list_events(db, start, end, svc._spaces_for(space))
    payload, conflicts = svc.serialize_events(db, events, space)
    return {
        "code": 0,
        "data": {"events": payload, "conflicts": conflicts, "space": space},
        "message": "ok",
    }


@router.get("/calendar/unscheduled")
def unscheduled(
    limit: int = 50, db: Session = Depends(get_db), space: str = Depends(current_space)
):
    return {
        "code": 0,
        "data": svc.unscheduled_tasks(db, limit=max(1, min(limit, 200)), space=space),
        "message": "ok",
    }


@router.get("/calendar/next-slot")
def next_slot(
    minutes: int = 30, day: Optional[str] = None, db: Session = Depends(get_db)
):
    schedule, workdays, _ = _ctx(db)
    target = date.fromisoformat(day) if day else date.today()
    slot = svc.next_free_slot(db, target, minutes, schedule, workdays)
    if not slot:
        return {"code": 0, "data": {"found": False}, "message": "当天没有足够长的空档"}
    return {
        "code": 0,
        "data": {
            "found": True,
            "start": slot[0].isoformat(timespec="seconds"),
            "end": slot[1].isoformat(timespec="seconds"),
        },
        "message": "ok",
    }


@router.get("/calendar/conflicts")
def conflicts(
    start: datetime, end: datetime, db: Session = Depends(get_db), space: str = Depends(current_space)
):
    start, end = svc.range_bounds(start, end)
    events = svc.list_events(db, start, end, svc._spaces_for(space))
    return {"code": 0, "data": svc.detect_conflicts(events, space), "message": "ok"}


# ---------------- 日程增删改 ----------------


@router.post("/calendar/events")
def create_event(body: EventIn, db: Session = Depends(get_db), space: str = Depends(current_space)):
    payload = body.model_dump(exclude={"force", "space"})
    row, conflicts = svc.create_event(
        db, payload, force=bool(body.force), space=body.space or space
    )
    cross_space = svc.cross_space_overlaps(db, body.start, body.end, body.space or space)
    if conflicts:
        return _conflict_response(
            conflicts, "与 %d 个日程时间重叠，确认后仍要添加？" % len(conflicts), cross_space
        )
    data = svc.event_payload(row)
    data["cross_space"] = cross_space
    return {
        "code": 0,
        "data": data,
        "message": "已添加" + _cross_space_note(cross_space),
    }


@router.put("/calendar/events/{event_id}")
def update_event(
    event_id: str, body: EventPatch, db: Session = Depends(get_db), space: str = Depends(current_space)
):
    row = svc.get_event(db, event_id)
    payload = body.model_dump(exclude_unset=True, exclude={"force"})
    row, conflicts = svc.update_event(db, row, payload, force=bool(body.force))
    start = body.start or (row.start if row else None)
    end = body.end or (row.end if row else None)
    cross_space = svc.cross_space_overlaps(db, start, end, space, exclude_ids=[event_id]) if start else []
    if conflicts:
        return _conflict_response(
            conflicts, "修改后与 %d 个日程时间重叠，确认后仍要保存？" % len(conflicts), cross_space
        )
    data = svc.event_payload(row)
    data["cross_space"] = cross_space
    return {
        "code": 0,
        "data": data,
        "message": "已保存" + _cross_space_note(cross_space),
    }


@router.delete("/calendar/events/{event_id}")
def delete_event(event_id: str, confirm: bool = False, db: Session = Depends(get_db)):
    if not confirm:
        return {"code": 40000, "data": None, "message": "删除日程需要确认（confirm=true）"}
    row = svc.get_event(db, event_id)
    svc.delete_event(db, row)
    return {"code": 0, "data": {"id": event_id}, "message": "已删除（任务本身保留）"}


# ---------------- 任务排期 ----------------


@router.post("/calendar/schedule-task")
def schedule_task(body: ScheduleTaskIn, db: Session = Depends(get_db)):
    task = task_service.get_task(db, body.task_id)
    status, row, conflicts, message = svc.schedule_task(
        db,
        task,
        start=body.start,
        end=body.end,
        duration=body.duration,
        buffer_minutes=body.buffer_minutes,
        force=bool(body.force),
        auto_place_day=body.auto_date,
    )
    if status == "conflict":
        start = body.start or (task.planned_start if task else None)
        cross_space = svc.cross_space_overlaps(db, start, body.end or start, task.space) if start else []
        return _conflict_response(conflicts, message + "，确认后仍要安排？", cross_space)
    if status == "failed":
        return {"code": 0, "data": {"ok": False, "message": message}, "message": message}
    cross_space = svc.cross_space_overlaps(
        db, row.start, row.end, task.space, exclude_ids=[row.id]
    )
    return {
        "code": 0,
        "data": {
            "ok": True,
            "event": svc.event_payload(row),
            "task": task_service.serialize_one(db, task),
            "cross_space": cross_space,
        },
        "message": message + _cross_space_note(cross_space),
    }


@router.post("/calendar/unschedule-task")
def unschedule_task(body: TaskRefIn, db: Session = Depends(get_db)):
    task = task_service.get_task(db, body.task_id)
    removed = svc.unschedule_task(db, task)
    return {
        "code": 0,
        "data": {"removed": removed, "task": task_service.serialize_one(db, task)},
        "message": "已从日历移除" if removed else "该任务本来就没有排期",
    }


# ---------------- 作息模板 ----------------


@router.post("/calendar/template")
def apply_template(body: TemplateIn, db: Session = Depends(get_db)):
    start_day = body.start_date or date.today()
    end_day = body.end_date or start_day
    result = svc.apply_template(db, start_day, end_day, overwrite=bool(body.overwrite))
    return {"code": 0, "data": result, "message": result["message"]}


@router.post("/calendar/template/clear")
def clear_template(body: TemplateIn, db: Session = Depends(get_db)):
    start_day = body.start_date or date.today()
    end_day = body.end_date or start_day
    removed = svc.clear_template(db, start_day, end_day)
    return {"code": 0, "data": {"removed": removed}, "message": "已清除 %d 个模板块" % removed}
