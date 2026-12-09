# -*- coding: utf-8 -*-
"""备份、恢复、导出接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import backup_service

router = APIRouter(tags=["backup"])


@router.post("/backup/create")
def create_backup(db: Session = Depends(get_db)):
    try:
        info = backup_service.create_backup(reason="manual")
        return {"code": 0, "data": info, "message": "备份完成"}
    except FileNotFoundError as exc:
        return {"code": 40401, "data": None, "message": str(exc)}


@router.get("/backup/list")
def list_backups():
    return {"code": 0, "data": backup_service.list_backups(), "message": "ok"}


@router.post("/backup/restore")
def restore(payload: dict, db: Session = Depends(get_db)):
    backup_id = str(payload.get("id", ""))
    confirm = bool(payload.get("confirm", False))
    if not backup_id:
        return {"code": 40000, "data": None, "message": "缺少备份 ID"}
    if not confirm:
        return {"code": 40000, "data": None, "message": "恢复会覆盖当前数据，需要 confirm=true"}
    try:
        result = backup_service.restore_backup(backup_id)
        return {"code": 0, "data": result, "message": "已恢复，请重启服务"}
    except FileNotFoundError as exc:
        return {"code": 40401, "data": None, "message": str(exc)}


@router.get("/backup/export")
def export_data():
    payload = backup_service.export_all()
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="worklifeos-export.json"'},
    )
