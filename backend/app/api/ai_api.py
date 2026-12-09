# -*- coding: utf-8 -*-
"""AI 助手接口（Phase 5）。

约定：
- 所有生成类接口只返回"建议"，不直接改数据；改数据必须走 /ai/suggestions/{id}/apply。
- 未配置 Key / 调用失败时返回 code=50301，前端展示原因，基础功能不受影响。
- 任何响应都不包含 API Key。
"""
from __future__ import annotations

import time
from datetime import date
from typing import Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from .deps import current_space
from ..services import ai_service as svc
from ..services.settings_service import get_setting, load_secrets

router = APIRouter(tags=["ai"])


class RunIn(BaseModel):
    scene: str
    user_input: Optional[str] = None
    day: Optional[date] = None
    week_start: Optional[date] = None


class ApplyIn(BaseModel):
    action_ids: List[int]
    # 用户在卡片上手动改过的空间：{"0": "work", "2": "life"}
    spaces: Optional[Dict[str, str]] = None


class RejectIn(BaseModel):
    note: Optional[str] = None


class ChatIn(BaseModel):
    message: str
    day: Optional[date] = None


class OptionalIn(BaseModel):
    message: Optional[str] = None
    day: Optional[date] = None
    week_start: Optional[date] = None


class TempTaskIn(BaseModel):
    text: str
    create: Optional[bool] = True


def _fail(exc: Exception):
    code = getattr(exc, "code", 50301)
    return {"code": code, "data": None, "message": str(exc)}


# ---------------- 状态与上下文 ----------------


@router.get("/ai/status")
def ai_status(db: Session = Depends(get_db)):
    conf = get_setting(db, "ai", {}) or {}
    ok, message = svc.availability(db)
    return {
        "code": 0,
        "data": {
            "available": ok,
            "message": message,
            "enabled": bool(conf.get("enabled", True)),
            "configured": bool(load_secrets().get("api_key")),
            "provider": conf.get("provider_label"),
            "model": conf.get("model"),
            "base_url": conf.get("base_url"),
            "scenes": [{"key": k, "label": v} for k, v in svc.SCENES.items() if k != "chat"],
            "send_scope": svc.send_scope_label(db),
        },
        "message": "ok",
    }


@router.get("/ai/context-preview")
def context_preview(
    scene: str = "daily_plan",
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    """明确告诉用户"这次会发什么数据出去"，且只给范围与条数，不返回具体内容。"""
    ctx = svc.build_context(db, space=space)
    return {
        "code": 0,
        "data": {
            "summary": svc.context_summary(ctx),
            "scope": svc.send_scope_label(db),
            "sample_titles": [t["title"] for t in (ctx.get("tasks") or [])[:5]],
        },
        "message": "ok",
    }


# ---------------- 生成建议 ----------------


@router.post("/ai/run")
def run(body: RunIn, db: Session = Depends(get_db), space: str = Depends(current_space)):
    try:
        data = svc.run_scene(
            db,
            body.scene,
            user_input=body.user_input or "",
            day=body.day,
            week_start=body.week_start,
            space=space,
        )
        return {"code": 0, "data": data, "message": "已生成建议，确认后才会生效"}
    except Exception as exc:
        return _fail(exc)


@router.post("/ai/temp-task")
def temp_task(
    body: TempTaskIn, db: Session = Depends(get_db), space: str = Depends(current_space)
):
    """临时任务：先记录成任务，再分析影响。记录本身不依赖 AI。"""
    text = (body.text or "").strip()
    if not text:
        return {"code": 40000, "data": None, "message": "请先描述这个临时任务"}

    from ..services import task_service

    created = None
    if body.create:
        try:
            created = task_service.create_task(db, {"title": text[:200], "source": "temp", "status": "inbox"})
        except ValueError as exc:
            return {"code": 40000, "data": None, "message": str(exc)}

    try:
        data = svc.run_scene(db, "temp_task", user_input=text, space=space)
        if created:
            data["created_task_id"] = created.id
        return {"code": 0, "data": data, "message": "已记录任务，并给出影响分析"}
    except Exception as exc:
        if not created:
            return _fail(exc)
        return {
            "code": 0,
            "data": {
                "id": None,
                "created_task_id": created.id,
                "summary": "任务已记录到「待整理」，但 AI 分析没成功：" + str(exc),
                "observations": [],
                "recommendations": [],
                "proposed_actions": [],
                "warnings": ["AI 不可用不影响任务记录，什么时候做由你自己定"],
            },
            "message": "任务已记录（AI 未生成分析）",
        }


@router.post("/ai/daily-plan")
def daily_plan(
    body: Optional[OptionalIn] = None,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    try:
        data = svc.run_scene(
            db, "daily_plan", user_input=(body.message if body else "") or "", space=space
        )
        return {"code": 0, "data": data, "message": "已生成今日规划建议"}
    except Exception as exc:
        return _fail(exc)


@router.post("/ai/weekly-report")
def weekly_report(
    body: Optional[OptionalIn] = None,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    try:
        data = svc.run_scene(
            db, "weekly_report", week_start=body.week_start if body else None, space=space
        )
        return {"code": 0, "data": data, "message": "已生成本周复盘"}
    except Exception as exc:
        return _fail(exc)


# ---------------- 建议的确认 / 拒绝 / 查询 ----------------


@router.get("/ai/suggestions")
def list_suggestions(
    limit: int = 20,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    space: str = Depends(current_space),
):
    return {
        "code": 0,
        "data": svc.list_suggestions(db, limit=limit, status=status, space=space),
        "message": "ok",
    }


@router.get("/ai/suggestions/{suggestion_id}")
def get_suggestion(suggestion_id: str, db: Session = Depends(get_db)):
    row = svc.get_suggestion(db, suggestion_id)
    return {"code": 0, "data": svc.suggestion_payload(row), "message": "ok"}


@router.post("/ai/suggestions/{suggestion_id}/apply")
def apply_suggestion(suggestion_id: str, body: ApplyIn, db: Session = Depends(get_db)):
    row = svc.get_suggestion(db, suggestion_id)
    try:
        result = svc.apply_suggestion(db, row, body.action_ids, space_overrides=body.spaces)
        message = "已执行 %d / %d 条" % (result["ok"], result["total"])
        by_space = result.get("by_space") or {}
        parts = []
        if by_space.get("work"):
            parts.append("WorkOS %d 条" % by_space["work"])
        if by_space.get("life"):
            parts.append("LifeOS %d 条" % by_space["life"])
        if parts:
            message += "（" + " · ".join(parts) + "）"
        return {"code": 0, "data": result, "message": message}
    except ValueError as exc:
        return {"code": 40000, "data": None, "message": str(exc)}


@router.post("/ai/suggestions/{suggestion_id}/undo")
def undo_suggestion(suggestion_id: str, db: Session = Depends(get_db)):
    row = svc.get_suggestion(db, suggestion_id)
    try:
        result = svc.undo_suggestion(db, row)
    except ValueError as exc:
        return {"code": 40000, "data": None, "message": str(exc)}
    message = "已撤销 %d 条" % result["undone"]
    if result["skipped"]:
        message += "，%d 条已不存在或已撤过" % result["skipped"]
    return {"code": 0, "data": result, "message": message}


@router.post("/ai/suggestions/{suggestion_id}/reject")
def reject_suggestion(suggestion_id: str, body: Optional[RejectIn] = None, db: Session = Depends(get_db)):
    row = svc.get_suggestion(db, suggestion_id)
    data = svc.reject_suggestion(db, row, body.note if body else None)
    return {"code": 0, "data": data, "message": "已拒绝，未做任何改动"}


# ---------------- 会话 ----------------


@router.get("/ai/conversations")
def conversations(limit: int = 20, db: Session = Depends(get_db)):
    return {"code": 0, "data": svc.list_conversations(db, limit=limit), "message": "ok"}


@router.get("/ai/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, db: Session = Depends(get_db)):
    return {"code": 0, "data": svc.conversation_messages(db, conversation_id), "message": "ok"}


@router.delete("/ai/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    svc.delete_conversation(db, conversation_id)
    return {"code": 0, "data": {"id": conversation_id}, "message": "会话已删除"}


# ---------------- 连通性测试（Phase 1 已有，保留） ----------------


@router.post("/ai/test")
def test_connection(db: Session = Depends(get_db)):
    conf = get_setting(db, "ai", {}) or {}
    key = load_secrets().get("api_key")
    base_url = (conf.get("base_url") or "").rstrip("/")
    model = conf.get("model") or ""

    if not base_url:
        return {"code": 40000, "data": None, "message": "请先填写 Base URL"}
    if not key:
        return {"code": 40000, "data": None, "message": "请先填写 API Key"}

    started = time.time()
    try:
        with httpx.Client(timeout=float(conf.get("timeout_seconds") or 30)) as client:
            resp = client.get(
                base_url + "/models", headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}
            )
        elapsed = int((time.time() - started) * 1000)
        if resp.status_code == 200:
            models = []
            try:
                models = [m.get("id") for m in resp.json().get("data", [])][:50]
            except Exception:
                pass
            return {
                "code": 0,
                "data": {
                    "ok": True,
                    "status": resp.status_code,
                    "latency_ms": elapsed,
                    "model": model,
                    "model_listed": (model in models) if models else None,
                    "models": models,
                },
                "message": "连接正常",
            }
        return {
            "code": 50301,
            "data": {"ok": False, "status": resp.status_code, "latency_ms": elapsed},
            "message": "服务返回 %s，请检查 Base URL 或 Key" % resp.status_code,
        }
    except Exception as exc:
        elapsed = int((time.time() - started) * 1000)
        return {
            "code": 50301,
            "data": {"ok": False, "latency_ms": elapsed, "error": type(exc).__name__},
            "message": "无法连接：%s（基础功能不受影响）" % type(exc).__name__,
        }
