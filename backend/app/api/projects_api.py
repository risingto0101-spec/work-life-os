# -*- coding: utf-8 -*-
"""项目与目标接口（Phase 4）。

进度全部由任务真实数据算出，不接受手工填百分比。
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from .deps import current_space
from ..services import project_service as svc

router = APIRouter(tags=["projects"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    domain_id: Optional[str] = None
    description: Optional[str] = None
    goal: Optional[str] = None
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    status: Optional[str] = None


class ProjectPatch(BaseModel):
    name: Optional[str] = None
    domain_id: Optional[str] = None
    description: Optional[str] = None
    goal: Optional[str] = None
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    status: Optional[str] = None


class MilestoneIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    due_date: Optional[date] = None
    sort_order: Optional[int] = None


class MilestonePatch(BaseModel):
    name: Optional[str] = None
    due_date: Optional[date] = None
    sort_order: Optional[int] = None
    is_done: Optional[bool] = None


class ReorderIn(BaseModel):
    ids: List[str]


@router.get("/projects")
def list_projects(
    status: Optional[str] = None,
    domain_id: Optional[str] = None,
    include_archived: bool = False,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    return {
        "code": 0,
        "data": svc.list_projects(
        db, status=status, domain_id=domain_id, include_archived=include_archived, space=space
    ),
        "message": "ok",
    }


@router.post("/projects")
def create_project(body: ProjectIn, db: Session = Depends(get_db), space: str = Depends(current_space)):
    payload = body.model_dump(exclude_unset=True)
    payload.setdefault("space", space)
    row = svc.create_project(db, payload)
    return {"code": 0, "data": {"id": row.id}, "message": "项目已创建"}


@router.get("/projects/{project_id}")
def project_detail(project_id: str, db: Session = Depends(get_db)):
    row = svc.get_project(db, project_id)
    return {"code": 0, "data": svc.detail(db, row), "message": "ok"}


@router.put("/projects/{project_id}")
def update_project(project_id: str, body: ProjectPatch, db: Session = Depends(get_db)):
    row = svc.get_project(db, project_id)
    svc.update_project(db, row, body.model_dump(exclude_unset=True))
    return {"code": 0, "data": svc.detail(db, row), "message": "已保存"}


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, confirm: bool = False, db: Session = Depends(get_db)):
    if not confirm:
        return {
            "code": 40000,
            "data": None,
            "message": "删除项目需要确认（confirm=true）。项目下的任务不会被删除，只会解除关联。",
        }
    row = svc.get_project(db, project_id)
    svc.delete_project(db, row)
    return {"code": 0, "data": {"id": project_id}, "message": "项目已删除，相关任务已保留"}


@router.post("/projects/{project_id}/milestones")
def add_milestone(project_id: str, body: MilestoneIn, db: Session = Depends(get_db)):
    row = svc.get_project(db, project_id)
    svc.add_milestone(db, row, body.model_dump(exclude_unset=True))
    return {"code": 0, "data": svc.detail(db, row), "message": "阶段已添加"}


@router.put("/projects/{project_id}/milestones/{milestone_id}")
def update_milestone(project_id: str, milestone_id: str, body: MilestonePatch, db: Session = Depends(get_db)):
    row = svc.get_project(db, project_id)
    svc.update_milestone(db, row, milestone_id, body.model_dump(exclude_unset=True))
    return {"code": 0, "data": svc.detail(db, row), "message": "阶段已更新"}


@router.delete("/projects/{project_id}/milestones/{milestone_id}")
def delete_milestone(project_id: str, milestone_id: str, db: Session = Depends(get_db)):
    row = svc.get_project(db, project_id)
    svc.delete_milestone(db, row, milestone_id)
    return {"code": 0, "data": svc.detail(db, row), "message": "阶段已删除（关联任务保留）"}


@router.post("/projects/{project_id}/milestones/reorder")
def reorder_milestones(project_id: str, body: ReorderIn, db: Session = Depends(get_db)):
    row = svc.get_project(db, project_id)
    svc.reorder_milestones(db, row, body.ids)
    return {"code": 0, "data": svc.detail(db, row), "message": "顺序已更新"}
