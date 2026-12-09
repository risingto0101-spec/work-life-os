# -*- coding: utf-8 -*-
"""设置、领域、个人规则相关接口。"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Domain
from ..services import settings_service as svc

router = APIRouter(tags=["settings"])

ALLOWED_SECTIONS = {"profile", "work", "schedule", "planning", "ai", "system"}


class DomainIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: Optional[str] = Field(default="#4b41b5", max_length=16)
    icon: Optional[str] = Field(default=None, max_length=32)


class DomainPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=64)
    color: Optional[str] = Field(default=None, max_length=16)
    icon: Optional[str] = Field(default=None, max_length=32)
    is_hidden: Optional[bool] = None
    sort_order: Optional[int] = None


class RuleIn(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class RulePatch(BaseModel):
    text: Optional[str] = Field(default=None, min_length=1, max_length=200)
    enabled: Optional[bool] = None


class ApiKeyIn(BaseModel):
    api_key: str = Field(min_length=4, max_length=200)


def _public_settings(db):
    data = svc.get_all_settings(db)
    secrets = svc.load_secrets()
    data["ai"] = dict(data.get("ai", {}))
    data["ai"]["has_key"] = bool(secrets.get("api_key"))
    data["ai"]["key_hint"] = ("***" + secrets["api_key"][-4:]) if secrets.get("api_key") else ""
    return data


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return {"code": 0, "data": _public_settings(db), "message": "ok"}


@router.put("/settings/{section}")
def update_settings(section: str, payload: dict, db: Session = Depends(get_db)):
    if section not in ALLOWED_SECTIONS:
        return {"code": 40000, "data": None, "message": "不支持的设置分组: " + section}
    if "api_key" in payload:
        payload.pop("api_key")  # Key 只能走专用接口，避免写进普通配置
    saved = svc.save_section(db, section, payload)
    return {"code": 0, "data": saved, "message": "已保存"}


@router.post("/settings/ai/key")
def set_api_key(body: ApiKeyIn, db: Session = Depends(get_db)):
    secrets = svc.load_secrets()
    secrets["api_key"] = body.api_key.strip()
    svc.save_secrets(secrets)
    return {"code": 0, "data": {"has_key": True}, "message": "API Key 已保存（仅存于本机后端）"}


@router.delete("/settings/ai/key")
def clear_api_key(db: Session = Depends(get_db)):
    secrets = svc.load_secrets()
    secrets.pop("api_key", None)
    svc.save_secrets(secrets)
    return {"code": 0, "data": {"has_key": False}, "message": "API Key 已清除"}


# ---------------- 领域 ----------------
@router.get("/domains")
def list_domains(include_hidden: bool = True, db: Session = Depends(get_db)):
    q = db.query(Domain).filter(Domain.deleted_at.is_(None))
    if not include_hidden:
        q = q.filter(Domain.is_hidden.is_(False))
    rows = q.order_by(Domain.sort_order.asc(), Domain.created_at.asc()).all()
    return {
        "code": 0,
        "data": [
            {
                "id": d.id,
                "name": d.name,
                "color": d.color,
                "icon": d.icon,
                "sort_order": d.sort_order,
                "is_hidden": d.is_hidden,
            }
            for d in rows
        ],
        "message": "ok",
    }


@router.post("/domains")
def create_domain(body: DomainIn, db: Session = Depends(get_db)):
    exists = (
        db.query(Domain)
        .filter(Domain.name == body.name, Domain.deleted_at.is_(None))
        .first()
    )
    if exists:
        return {"code": 40000, "data": None, "message": "领域名称已存在"}
    count = db.query(Domain).filter(Domain.deleted_at.is_(None)).count()
    row = Domain(name=body.name.strip(), color=body.color or "#4b41b5", icon=body.icon, sort_order=count)
    db.add(row)
    db.commit()
    return {"code": 0, "data": {"id": row.id, "name": row.name}, "message": "已创建"}


@router.put("/domains/{domain_id}")
def update_domain(domain_id: str, body: DomainPatch, db: Session = Depends(get_db)):
    row = db.query(Domain).filter(Domain.id == domain_id, Domain.deleted_at.is_(None)).first()
    if not row:
        return {"code": 40401, "data": None, "message": "领域不存在"}
    for field in ("name", "color", "icon", "is_hidden", "sort_order"):
        value = getattr(body, field)
        if value is not None:
            setattr(row, field, value)
    db.commit()
    return {"code": 0, "data": {"id": row.id}, "message": "已更新"}


@router.delete("/domains/{domain_id}")
def delete_domain(domain_id: str, confirm: bool = False, db: Session = Depends(get_db)):
    if not confirm:
        return {"code": 40000, "data": None, "message": "删除领域需要确认（confirm=true）"}
    row = db.query(Domain).filter(Domain.id == domain_id, Domain.deleted_at.is_(None)).first()
    if not row:
        return {"code": 40401, "data": None, "message": "领域不存在"}
    row.deleted_at = datetime.now()
    db.commit()
    return {"code": 0, "data": {"id": domain_id}, "message": "已删除（历史数据保留）"}


# ---------------- 个人规则 ----------------
@router.get("/rules")
def list_rules(db: Session = Depends(get_db)):
    return {"code": 0, "data": svc.get_setting(db, "rules", []), "message": "ok"}


@router.post("/rules")
def create_rule(body: RuleIn, db: Session = Depends(get_db)):
    rules = svc.get_setting(db, "rules", []) or []
    rules.append({"id": str(uuid.uuid4()), "text": body.text.strip(), "enabled": True, "builtin": False})
    svc.set_setting(db, "rules", rules)
    return {"code": 0, "data": rules, "message": "已添加"}


@router.put("/rules/{rule_id}")
def update_rule(rule_id: str, body: RulePatch, db: Session = Depends(get_db)):
    rules = svc.get_setting(db, "rules", []) or []
    found = False
    for item in rules:
        if item.get("id") == rule_id:
            if body.text is not None:
                item["text"] = body.text.strip()
            if body.enabled is not None:
                item["enabled"] = body.enabled
            found = True
            break
    if not found:
        return {"code": 40401, "data": None, "message": "规则不存在"}
    svc.set_setting(db, "rules", rules)
    return {"code": 0, "data": rules, "message": "已更新"}


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str, db: Session = Depends(get_db)):
    rules = svc.get_setting(db, "rules", []) or []
    left = [r for r in rules if r.get("id") != rule_id]
    if len(left) == len(rules):
        return {"code": 40401, "data": None, "message": "规则不存在"}
    svc.set_setting(db, "rules", left)
    return {"code": 0, "data": left, "message": "已删除"}
