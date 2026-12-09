# -*- coding: utf-8 -*-
"""任务相关接口（Phase 2）。

约定：
- 所有写操作统一返回最新任务对象，前端无需二次请求。
- 业务错误通过 ValueError 抛出，由全局处理器转成 {code:40000, message:"中文原因"}。
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from .deps import current_space
from ..services import task_service as svc
from ..services.settings_service import get_setting

router = APIRouter(tags=["tasks"])


# ---------------- 入参模型 ----------------


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    domain_id: Optional[str] = None
    project_id: Optional[str] = None
    milestone_id: Optional[str] = None
    priority: Optional[str] = None
    quadrant: Optional[str] = None
    urgency: Optional[int] = None
    importance: Optional[int] = None
    estimated_duration: Optional[int] = None
    actual_duration: Optional[int] = None
    due_date: Optional[datetime] = None
    planned_start: Optional[datetime] = None
    planned_end: Optional[datetime] = None
    status: Optional[str] = None
    source: Optional[str] = None
    space: Optional[str] = None
    repeat_rule: Optional[str] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    domain_id: Optional[str] = None
    project_id: Optional[str] = None
    milestone_id: Optional[str] = None
    priority: Optional[str] = None
    quadrant: Optional[str] = None
    urgency: Optional[int] = None
    importance: Optional[int] = None
    estimated_duration: Optional[int] = None
    actual_duration: Optional[int] = None
    due_date: Optional[datetime] = None
    planned_start: Optional[datetime] = None
    planned_end: Optional[datetime] = None
    status: Optional[str] = None
    source: Optional[str] = None
    space: Optional[str] = None
    repeat_rule: Optional[str] = None


class CompleteIn(BaseModel):
    actual_minutes: Optional[int] = None


class DeferIn(BaseModel):
    new_due: Optional[datetime] = None
    reason: Optional[str] = None


class SubtaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    sort_order: Optional[int] = None


class SubtaskPatch(BaseModel):
    title: Optional[str] = None
    is_done: Optional[bool] = None
    sort_order: Optional[int] = None


class TimeEntryIn(BaseModel):
    minutes: Optional[int] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None


class BulkIn(BaseModel):
    ids: List[str]
    action: str
    value: Optional[dict] = None


def _split(value: Optional[str]) -> Optional[List[str]]:
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


# ---------------- 查询 ----------------


@router.get("/tasks")
def list_tasks(
    status: Optional[str] = None,
    domain_id: Optional[str] = None,
    project_id: Optional[str] = None,
    priority: Optional[str] = None,
    quadrant: Optional[str] = None,
    q: Optional[str] = None,
    due_before: Optional[datetime] = None,
    due_after: Optional[datetime] = None,
    overdue: bool = False,
    sort: str = "smart",
    limit: int = 500,
    offset: int = 0,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    items, total = svc.list_tasks(
        db,
        statuses=_split(status),
        domain_id=domain_id,
        project_id=project_id,
        priorities=_split(priority),
        quadrant=quadrant,
        search=q,
        due_before=due_before,
        due_after=due_after,
        overdue_only=overdue,
        sort=sort,
        limit=max(1, min(limit, 2000)),
        offset=max(0, offset),
        space=space,
    )
    return {"code": 0, "data": {"items": items, "total": total}, "message": "ok"}


@router.get("/tasks/stats")
def task_stats(db: Session = Depends(get_db), space: str = Depends(current_space)):
    planning = get_setting(db, "planning", {}) or {}
    max_core = int(planning.get("max_core_tasks") or 3)
    return {"code": 0, "data": svc.stats(db, max_core=max_core, space=space), "message": "ok"}


@router.get("/tasks/{task_id}")
def task_detail(task_id: str, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "ok"}


# ---------------- 增删改 ----------------


@router.post("/tasks")
def create_task(body: TaskCreate, db: Session = Depends(get_db), space: str = Depends(current_space)):
    payload = body.model_dump(exclude_unset=True)
    payload.setdefault("space", space)
    task = svc.create_task(db, payload)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已加入 " + svc.STATUS_LABEL[task.status]}


@router.put("/tasks/{task_id}")
def update_task(task_id: str, body: TaskUpdate, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    payload = body.model_dump(exclude_unset=True)
    task = svc.update_task(db, task, payload)
    # 计划时间改动必须同步到日历，避免任务与日程两处时间不一致
    if "planned_start" in payload or "planned_end" in payload:
        from ..services import calendar_service

        calendar_service.sync_from_task(db, task)
        task = svc.get_task(db, task_id)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已保存"}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, confirm: bool = False, db: Session = Depends(get_db)):
    if not confirm:
        return {"code": 40000, "data": None, "message": "删除任务需要确认（confirm=true）"}
    task = svc.get_task(db, task_id)
    svc.delete_task(db, task)
    return {"code": 0, "data": {"id": task_id}, "message": "任务已删除"}


# ---------------- 状态动作 ----------------


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: str, body: Optional[CompleteIn] = None, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    minutes = body.actual_minutes if body else None
    task = svc.complete_task(db, task, minutes)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已完成"}


@router.post("/tasks/{task_id}/start")
def start_task(task_id: str, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    task = svc.start_task(db, task)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已开始"}


@router.post("/tasks/{task_id}/defer")
def defer_task(task_id: str, body: Optional[DeferIn] = None, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    payload = body or DeferIn()
    task = svc.defer_task(db, task, payload.new_due, payload.reason)
    return {
        "code": 0,
        "data": svc.serialize_one(db, task),
        "message": "已延期（第 %d 次）" % (task.defer_count or 0),
    }


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    task = svc.cancel_task(db, task)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已取消"}


@router.post("/tasks/{task_id}/reopen")
def reopen_task(task_id: str, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    task = svc.update_task(db, task, {"status": "todo"})
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已重新打开"}


# ---------------- 子任务 ----------------


@router.post("/tasks/{task_id}/subtasks")
def add_subtask(task_id: str, body: SubtaskIn, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    svc.add_subtask(db, task, body.title, body.sort_order)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "子任务已添加"}


@router.put("/tasks/{task_id}/subtasks/{subtask_id}")
def update_subtask(task_id: str, subtask_id: str, body: SubtaskPatch, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    svc.update_subtask(db, task, subtask_id, body.model_dump(exclude_unset=True))
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "已更新"}


@router.delete("/tasks/{task_id}/subtasks/{subtask_id}")
def delete_subtask(task_id: str, subtask_id: str, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    svc.delete_subtask(db, task, subtask_id)
    return {"code": 0, "data": svc.serialize_one(db, task), "message": "子任务已删除"}


# ---------------- 实际耗时 ----------------


@router.post("/tasks/{task_id}/time-entries")
def add_time_entry(task_id: str, body: TimeEntryIn, db: Session = Depends(get_db)):
    task = svc.get_task(db, task_id)
    task = svc.add_time_entry(db, task, body.minutes, body.start, body.end)
    return {
        "code": 0,
        "data": svc.serialize_one(db, task),
        "message": "已记录 %d 分钟" % (task.actual_duration or 0),
    }


# ---------------- 批量 ----------------


@router.post("/tasks/bulk")
def bulk(body: BulkIn, db: Session = Depends(get_db)):
    result = svc.bulk_action(db, body.ids, body.action, body.value)
    message = "已处理 %d 项" % result["ok"]
    if result["failed"]:
        message += "，%d 项跳过" % len(result["failed"])
    return {"code": 0, "data": result, "message": message}
