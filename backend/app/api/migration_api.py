# -*- coding: utf-8 -*-
"""跨空间批量迁移接口（Phase 7）。

预检 → 试运行 → 执行 → 回滚，四步都在这里。
迁移只改归属，不改任务内容；整批一个事务，出错全回滚。
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import migration_service as svc

router = APIRouter(tags=["migrations"])


class MigrateIn(BaseModel):
    task_ids: List[str] = Field(default_factory=list)
    to_space: str


class RunIn(MigrateIn):
    dry_run: bool = False


@router.post("/migrations/preview")
def preview(body: MigrateIn, db: Session = Depends(get_db)):
    """只读预检：分出可迁 / 跳过 / 需处理 / 阻断，并列出缺时间的任务。"""
    return {"code": 0, "data": svc.analyze(db, body.task_ids, body.to_space), "message": "ok"}


@router.post("/migrations/run")
def run(body: RunIn, db: Session = Depends(get_db)):
    data = svc.run(db, body.task_ids, body.to_space, dry_run=body.dry_run)
    return {"code": 0, "data": data, "message": data.get("message") or "ok"}


@router.get("/migrations")
def list_batches(limit: int = 20, db: Session = Depends(get_db)):
    return {"code": 0, "data": svc.list_batches(db, limit=max(1, min(limit, 100))), "message": "ok"}


@router.get("/migrations/{batch_id}")
def batch_detail(batch_id: str, db: Session = Depends(get_db)):
    row = svc.get_batch(db, batch_id)
    return {"code": 0, "data": svc.batch_payload(db, row, with_items=True), "message": "ok"}


@router.post("/migrations/{batch_id}/rollback")
def rollback(batch_id: str, db: Session = Depends(get_db)):
    data = svc.rollback(db, batch_id)
    return {"code": 0, "data": data, "message": data["message"]}
