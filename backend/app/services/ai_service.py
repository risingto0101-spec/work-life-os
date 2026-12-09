# -*- coding: utf-8 -*-
"""AI 规划助手服务（Phase 5）。

三条硬规则：
1. **AI 只提建议**：任何写操作都必须由用户在前端逐条确认（apply 接口显式传 action_ids），
   模型输出永远不会被直接写进数据库。
2. **后端校验**：模型返回的每条动作都要在这里对齐真实数据——对象是否存在、改前值是否仍成立、
   目标值是否合法。不成立的标 stale，前端显示"已过期"，不允许应用。
3. **失败不影响基础功能**：没配置 Key、网络不通、返回不是 JSON，都只返回一条中文错误，
   任务/日历/项目照常可用；API Key 只从 data/secrets.json 读，永不出现在任何响应里。
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, time as dtime, timedelta
from typing import Dict, List, Optional, Tuple

import httpx

from ..spaces import SPACES, normalize_space
from ..models import (
    AiConversation,
    AiMessage,
    AiSuggestion,
    CalendarEvent,
    Domain,
    Milestone,
    Project,
    Subtask,
    Task,
    WeeklyReview,
)
from . import calendar_service, project_service, task_service
from . import space_router
from .settings_service import get_setting, load_secrets

SCENES = {
    "daily_plan": "每日规划",
    "temp_task": "临时任务分析",
    "replan": "计划调整",
    "weekly_report": "每周复盘",
    "chat": "自由提问",
}

PRIORITIES = ("P0", "P1", "P2", "P3")
QUADRANTS = ("q1", "q2", "q3", "q4")

# 允许模型发起的动作类型（白名单）
ACTION_KINDS = {
    # 任务
    "create_task": "新建任务",
    "update_task": "调整任务字段",
    "schedule_task": "把任务排进日历",
    "complete_task": "标记任务完成",
    "defer_task": "延期任务",
    "split_task": "拆成子任务",
    # 项目与里程碑
    "create_project": "新建项目",
    "update_project": "更新项目",
    "add_milestone": "加里程碑",
    "complete_milestone": "完成里程碑",
    # 日程
    "create_event": "新建日程",
    "move_event": "移动日程时间",
    "delete_event": "删除日程",
}

# 会「新建对象」的动作：后面的动作可以用 target_index 指向它们，实现一次改多个模块
CREATE_KINDS = ("create_task", "create_project", "create_event", "add_milestone", "split_task")

TASK_FIELDS = (
    "priority",
    "quadrant",
    "due_date",
    "estimated_duration",
    "planned_start",
    "planned_end",
)

SCHEMA_HINT = """请只输出一个 JSON 对象，不要输出任何解释性文字或 Markdown 代码块，结构如下：
{
  "summary": "一句话结论（必填，不超过 60 字）",
  "observations": ["基于给定数据看到的事实，2-4 条"],
  "recommendations": [{"title": "建议标题", "detail": "具体怎么做", "why": "为什么这样建议"}],
  "proposed_actions": [
    {
      "kind": "create_task | update_task | schedule_task | complete_task | defer_task | split_task | create_project | update_project | add_milestone | complete_milestone | create_event | move_event | delete_event",
      "target_id": "已有对象的真实 id（新建类动作留空）",
      "target_index": "可选：指向本次 proposed_actions 里第几条新建动作的产物（从 0 开始），用于「先建项目再加里程碑」这类联动",
      "target_title": "对象标题（用于人看）",
      "reason": "为什么改这一条",
      "changes": {"字段名": "新值"}
    }
  ],
  "affected_items": ["会被影响的其他事项"],
  "warnings": ["风险或不确定的地方"]
}

动作字段约定：
- create_task：changes 含 title、estimated_duration、due_date、priority、project_id
- update_task：changes 可含 priority(P0-P3)、quadrant(q1-q4/null)、due_date(ISO 时间)、estimated_duration(分钟)、planned_start/planned_end(ISO 时间)
- schedule_task：changes 含 start(ISO 时间)、duration(分钟)；也可以给 end(ISO 时间)，系统会自己算时长
- split_task：changes 含 subtasks（数组，每项 {"title":"步骤名","estimated_duration":30}）
- create_project：changes 含 name、goal、due_date
- update_project：changes 可含 status(active/paused/completed/archived)、due_date、goal
- add_milestone：changes 含 title、due_date；target_id 或 target_index 指向项目
- complete_milestone：target_id 指向里程碑
- create_event：changes 含 title、event_type(work/study/family/life/rest/other)、start、duration 或 end
- move_event：changes 含 start、duration 或 end
- delete_event：target_id 指向日程
- complete_task / defer_task：defer_task 的 changes 可含 new_due、reason

联动要求（很重要）：
- 拆任务就一并给出 schedule_task，别只拆不排；
- 新建项目后如果要加里程碑，用 target_index 指向前一条，不要编造 id；
- 只使用上下文中真实存在的 id；没有把握就不要给动作，宁可在 warnings 里说明。"""


class AIError(Exception):
    def __init__(self, message: str, code: int = 50301):
        super().__init__(message)
        self.code = code


# ---------------- 配置 ----------------


def ai_config(db) -> dict:
    return get_setting(db, "ai", {}) or {}


def is_configured(db) -> bool:
    conf = ai_config(db)
    return bool(load_secrets().get("api_key")) and bool(conf.get("base_url")) and bool(conf.get("model"))


def availability(db) -> Tuple[bool, str]:
    conf = ai_config(db)
    if not conf.get("enabled", True):
        return False, "AI 已在设置页关闭。基础功能不受影响。"
    if not load_secrets().get("api_key"):
        return False, "还没填 API Key。到「设置 → AI 配置」填入后即可使用；在那之前所有任务/日历功能照常可用。"
    if not conf.get("base_url"):
        return False, "还没填 Base URL（例如 https://api.deepseek.com/v1）。"
    if not conf.get("model"):
        return False, "还没填模型名（例如 deepseek-chat）。"
    return True, "ok"


# ---------------- 上下文 ----------------


def _iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def build_context(
    db,
    day: Optional[date] = None,
    include: Optional[Dict[str, bool]] = None,
    space: Optional[str] = None,
) -> dict:
    """按用户勾选的发送范围组织上下文。默认最小化：只发当前场景需要的。"""
    conf = ai_config(db)
    scope = dict(conf.get("send_scope") or {})
    if include:
        scope.update(include)
    day = day or date.today()

    ctx: dict = {"today": day.isoformat(), "weekday": "周" + "一二三四五六日"[day.weekday()]}
    if space:
        # 另一个空间的数据一概不进上下文：模型看不到，也就不可能说漏
        ctx["space"] = space
        ctx["space_label"] = SPACES.get(space, space)

    schedule = get_setting(db, "schedule", {}) or {}
    work = get_setting(db, "work", {}) or {}
    planning = get_setting(db, "planning", {}) or {}
    ctx["schedule"] = {
        "wake": schedule.get("wake"),
        "work_end": schedule.get("work_end"),
        "dinner_end": schedule.get("dinner_end"),
        "free_end": schedule.get("free_end"),
        "wash_before": schedule.get("wash_before"),
    }
    ctx["planning"] = {
        "max_core_tasks": planning.get("max_core_tasks"),
        "load_ratio": planning.get("load_ratio"),
        "buffer_minutes": planning.get("buffer_minutes"),
    }
    ctx["is_workday"] = day.weekday() in (work.get("workdays") or [0, 1, 2, 3, 4])

    if scope.get("rules", True):
        rules = [r.get("text") for r in (get_setting(db, "rules", []) or []) if r.get("enabled")]
        ctx["rules"] = rules

    if scope.get("tasks", True):
        task_query = db.query(Task).filter(
            Task.deleted_at.is_(None), Task.status.in_(task_service.OPEN_STATUSES)
        )
        if space:
            task_query = task_query.filter(Task.space == space)
        rows = task_query.all()
        rows.sort(
            key=lambda t: (
                task_service.PRIORITY_ORDER.get(t.priority, 9),
                t.due_date or datetime.max,
            )
        )
        project_query = db.query(Project).filter(Project.deleted_at.is_(None))
        if space:
            project_query = project_query.filter(Project.space == space)
        projects = {p.id: p for p in project_query.all()}
        ctx["tasks"] = [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "quadrant": task_service.quadrant_of(t),
                "due_date": _iso(t.due_date),
                "estimated_duration": t.estimated_duration,
                "planned_start": _iso(t.planned_start),
                "defer_count": t.defer_count or 0,
                "project": projects.get(t.project_id).name if projects.get(t.project_id) else None,
            }
            for t in rows[:40]
        ]
        ctx["task_stats"] = task_service.stats(
            db, max_core=int(planning.get("max_core_tasks") or 3), space=space
        )

    if scope.get("calendar", True):
        start = datetime.combine(day, dtime.min)
        end = start + timedelta(days=1)
        events = calendar_service.list_events(
            db, start, end, calendar_service._spaces_for(space) if space else None
        )
        if space:
            events = [e for e in events if calendar_service._visible_in(calendar_service._ev_space(e), space)]
        ctx["today_events"] = [
            {
                "id": e.id,
                "title": e.title,
                "start": _iso(e.start),
                "end": _iso(e.end),
                "type": e.event_type,
                "is_fixed": bool(e.is_fixed),
                "task_id": e.task_id,
            }
            for e in events
        ]
        ctx["load"] = calendar_service.day_load(events, day, schedule, calendar_service.workdays_of(work))
        ctx["conflicts"] = calendar_service.detect_conflicts(events)
        ctx["unscheduled"] = calendar_service.unscheduled_tasks(db, limit=15, space=space)

    if scope.get("projects", True):
        project_query = db.query(Project).filter(
            Project.deleted_at.is_(None), Project.status == "active"
        )
        if space:
            project_query = project_query.filter(Project.space == space)
        rows = project_query.all()
        from . import project_service

        ctx["projects"] = [
            {
                "id": p.id,
                "name": p.name,
                "goal": p.goal,
                "due_date": _iso(p.due_date),
                "percent": project_service.compute_progress(
                    [t for t in db.query(Task).filter(Task.project_id == p.id, Task.deleted_at.is_(None)).all()]
                )["percent"],
            }
            for p in rows[:10]
        ]

    return ctx


def context_summary(ctx: dict) -> dict:
    return {
        "tasks": len(ctx.get("tasks") or []),
        "today_events": len(ctx.get("today_events") or []),
        "projects": len(ctx.get("projects") or []),
        "rules": len(ctx.get("rules") or []),
        "has_schedule": bool(ctx.get("schedule")),
    }


def send_scope_label(db) -> List[dict]:
    conf = ai_config(db)
    scope = conf.get("send_scope") or {}
    labels = {
        "tasks": "任务与截止时间",
        "calendar": "今日日程与负荷",
        "projects": "进行中的项目",
        "reviews": "历史复盘记录",
        "rules": "个人管理规则",
    }
    return [{"key": k, "label": v, "enabled": bool(scope.get(k, True))} for k, v in labels.items()]


# ---------------- 模型调用 ----------------


def _request_model(db, messages: List[dict], json_mode: bool = True) -> dict:
    ok, message = availability(db)
    if not ok:
        raise AIError(message)

    conf = ai_config(db)
    key = load_secrets().get("api_key")
    base_url = (conf.get("base_url") or "").rstrip("/")
    url = base_url + "/chat/completions"
    payload = {
        "model": conf.get("model"),
        "messages": messages,
        "temperature": float(conf.get("temperature") or 0.4),
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    started = time.time()
    try:
        with httpx.Client(timeout=float(conf.get("timeout_seconds") or 60)) as client:
            resp = client.post(
                url,
                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                json=payload,
            )
            if resp.status_code == 400 and json_mode:
                # 有的兼容服务不支持 response_format，退一步再试一次
                payload.pop("response_format", None)
                resp = client.post(
                    url,
                    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                    json=payload,
                )
    except httpx.TimeoutException:
        raise AIError("调用超时（%s 秒）。可以到设置页把超时调大，或稍后再试。" % conf.get("timeout_seconds"))
    except Exception as exc:  # 网络问题不应该让页面崩
        raise AIError("连不上模型服务（%s）。基础功能不受影响。" % type(exc).__name__)

    latency = int((time.time() - started) * 1000)
    if resp.status_code != 200:
        detail = ""
        try:
            body = resp.json()
            detail = (body.get("error") or {}).get("message") or ""
        except Exception:
            detail = resp.text[:160]
        raise AIError("模型服务返回 %s：%s" % (resp.status_code, detail or "无详细信息"))

    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except Exception:
        raise AIError("模型返回格式异常（缺少 choices）")

    usage = data.get("usage") or {}
    return {
        "content": content or "",
        "latency_ms": latency,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "model": data.get("model") or conf.get("model"),
    }


def _parse_json(text: str) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except Exception:
            pass
    raise AIError("模型没有返回合法的 JSON，已放弃本次建议（没有写入任何数据）")


# ---------------- 动作校验 ----------------


def _parse_dt(value) -> Optional[datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("/", "-")
    if text.endswith("Z"):
        text = text[:-1]
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError("时间格式看不懂：" + str(value))


def _resolve_duration(changes: dict, start: datetime, fallback: int) -> int:
    """时长优先取 duration；模型只给了 end 就用 end-start 反推，不要静默套默认值。"""
    raw = changes.get("duration")
    if raw not in (None, ""):
        try:
            duration = int(raw)
        except (TypeError, ValueError):
            raise ValueError("时长必须是分钟数")
    else:
        end = _parse_dt(changes.get("end"))
        if end is None:
            duration = fallback
        else:
            delta = end - start
            if delta.total_seconds() <= 0:
                raise ValueError("结束时间必须晚于开始时间")
            duration = int(round(delta.total_seconds() / 60.0))
    if duration < 5 or duration > 24 * 60:
        raise ValueError("时长需在 5–1440 分钟之间")
    return duration


def _clean_changes(kind: str, changes: dict) -> dict:
    out: dict = {}
    if kind == "update_task":
        for key in TASK_FIELDS:
            if key not in changes:
                continue
            value = changes[key]
            if key == "priority":
                if value is None:
                    continue
                if str(value).upper() not in PRIORITIES:
                    raise ValueError("优先级只能是 P0–P3")
                out[key] = str(value).upper()
            elif key == "quadrant":
                if value is None or value == "":
                    out[key] = None
                elif str(value) not in QUADRANTS:
                    raise ValueError("四象限只能是 q1–q4 或空")
                else:
                    out[key] = str(value)
            elif key in ("due_date", "planned_start", "planned_end"):
                out[key] = _parse_dt(value)
            elif key == "estimated_duration":
                minutes = int(value)
                if minutes < 5 or minutes > 24 * 60:
                    raise ValueError("预计耗时需在 5–1440 分钟之间")
                out[key] = minutes
    elif kind == "schedule_task":
        out["start"] = _parse_dt(changes.get("start"))
        if not out["start"]:
            raise ValueError("排期动作缺少 start")
        out["duration"] = _resolve_duration(changes, out["start"], 30)
    elif kind == "move_event":
        out["start"] = _parse_dt(changes.get("start"))
        if not out["start"]:
            raise ValueError("移动日程缺少 start")
        out["duration"] = _resolve_duration(changes, out["start"], 60)
    elif kind == "create_task":
        title = (changes.get("title") or "").strip()
        if not title:
            raise ValueError("新任务缺少标题")
        out["title"] = title[:200]
        if changes.get("estimated_duration"):
            out["estimated_duration"] = int(changes["estimated_duration"])
        if changes.get("due_date"):
            out["due_date"] = _parse_dt(changes["due_date"])
        if changes.get("priority") and str(changes["priority"]).upper() in PRIORITIES:
            out["priority"] = str(changes["priority"]).upper()
    elif kind == "defer_task":
        if changes.get("new_due"):
            out["new_due"] = _parse_dt(changes["new_due"])
        if changes.get("reason"):
            out["reason"] = str(changes["reason"])[:200]
    elif kind == "split_task":
        items = changes.get("subtasks")
        if not isinstance(items, list) or not items:
            raise ValueError("拆任务需要给出子任务列表")
        cleaned = []
        for item in items[:20]:
            if isinstance(item, dict):
                title = str(item.get("title") or "").strip()
                minutes = item.get("estimated_duration")
            else:
                title = str(item).strip()
                minutes = None
            if not title:
                continue
            entry = {"title": title[:200]}
            if minutes:
                value = int(minutes)
                if value < 5 or value > 24 * 60:
                    raise ValueError("子任务时长需在 5–1440 分钟之间")
                entry["estimated_duration"] = value
            cleaned.append(entry)
        if not cleaned:
            raise ValueError("子任务列表里没有有效标题")
        out["subtasks"] = cleaned
    elif kind == "create_project":
        name = (changes.get("name") or "").strip()
        if not name:
            raise ValueError("新项目缺少名称")
        out["name"] = name[:128]
        if changes.get("goal"):
            out["goal"] = str(changes["goal"])[:1000]
        if changes.get("due_date"):
            out["due_date"] = _parse_dt(changes["due_date"])
    elif kind == "update_project":
        if changes.get("status"):
            status_value = str(changes["status"])
            if status_value not in project_service.PROJECT_STATUS:
                raise ValueError("未知项目状态")
            out["status"] = status_value
        if changes.get("goal") is not None:
            out["goal"] = str(changes["goal"])[:1000]
        if changes.get("due_date"):
            out["due_date"] = _parse_dt(changes["due_date"])
        if not out:
            raise ValueError("没有给出任何要改的项目字段")
    elif kind == "add_milestone":
        title = (changes.get("title") or "").strip()
        if not title:
            raise ValueError("里程碑缺少标题")
        out["title"] = title[:200]
        if changes.get("due_date"):
            out["due_date"] = _parse_dt(changes["due_date"])
    elif kind == "create_event":
        title = (changes.get("title") or "").strip()
        if not title:
            raise ValueError("新日程缺少标题")
        event_type = str(changes.get("event_type") or "other")
        if event_type not in calendar_service.EVENT_TYPES:
            raise ValueError("日程类型只能是：" + "、".join(calendar_service.EVENT_TYPES.keys()))
        start = _parse_dt(changes.get("start"))
        if not start:
            raise ValueError("新日程缺少开始时间")
        out["title"] = title[:200]
        out["event_type"] = event_type
        out["start"] = start
        out["duration"] = _resolve_duration(changes, start, 60)
    return out


def _task_before(db, task: Task, fields: List[str]) -> dict:
    out = {}
    for key in fields:
        value = getattr(task, key, None)
        out[key] = _iso(value) if isinstance(value, (datetime, date)) else value
    return out


def validate_action(db, action: dict) -> dict:
    """把模型给的动作对齐真实数据，生成 before/after 预览与可执行性判断。"""
    kind = str(action.get("kind") or "").strip()
    hint = action.get("space")
    hint = str(hint).strip().lower() if hint else None
    if hint not in ("life", "work"):
        hint = None
    result = {
        "kind": kind,
        "kind_label": ACTION_KINDS.get(kind, kind or "未知动作"),
        "target_id": action.get("target_id") or None,
        "target_title": action.get("target_title") or None,
        "reason": (action.get("reason") or "").strip()[:300],
        "space_hint": hint,
        "space_reason_hint": (action.get("space_reason") or "").strip()[:60] or None,
        "before": {},
        "after": {},
        "stale": False,
        "invalid": False,
        "message": "",
    }

    if kind not in ACTION_KINDS:
        result["invalid"] = True
        result["message"] = "不支持的动作类型"
        return result

    try:
        changes = _clean_changes(kind, action.get("changes") or {})
    except (ValueError, TypeError) as exc:
        result["invalid"] = True
        result["message"] = str(exc)
        return result

    if kind in ("create_task", "create_project", "create_event"):
        result["after"] = {
            k: _iso(v) if isinstance(v, (datetime, date)) else v for k, v in changes.items()
        }
        return result

    # target_index：指向本批里前面某条新建动作的产物，等到批量校验时再解析
    target_index = action.get("target_index")
    if target_index is not None:
        try:
            result["target_index"] = int(target_index)
        except (TypeError, ValueError):
            result["invalid"] = True
            result["message"] = "target_index 必须是整数"
            return result
        result["after"] = {
            k: _iso(v) if isinstance(v, (datetime, date)) else v for k, v in changes.items()
        }
        return result

    target_id = result["target_id"]
    if not target_id:
        result["invalid"] = True
        result["message"] = "缺少对象 id"
        return result

    if kind in ("update_task", "schedule_task", "complete_task", "defer_task"):
        task = db.query(Task).filter(Task.id == target_id, Task.deleted_at.is_(None)).first()
        if not task:
            result["invalid"] = True
            result["message"] = "任务不存在（可能已被删除）"
            return result
        result["target_title"] = task.title
        result["before"] = _task_before(db, task, list(changes.keys())) if kind == "update_task" else {
            "status": task.status,
            "due_date": _iso(task.due_date),
            "planned_start": _iso(task.planned_start),
        }
        result["after"] = {k: _iso(v) if isinstance(v, (datetime, date)) else v for k, v in changes.items()}

        if kind == "update_task":
            if not changes:
                result["invalid"] = True
                result["message"] = "没有给出任何要改的字段"
                return result
            # 模型如果自己声明了"改前值"，和数据库不一致就说明它看到的是旧数据
            claimed = action.get("before") or {}
            for key, claimed_value in claimed.items():
                if key in result["before"]:
                    actual = result["before"][key]
                    if claimed_value is not None and str(claimed_value) != str(actual):
                        result["stale"] = True
                        result["message"] = "模型参考的旧值已变（%s：%s → %s），需要重新生成建议" % (
                            key,
                            claimed_value,
                            actual,
                        )
                        break
        if kind == "schedule_task":
            start = changes["start"]
            end = start + timedelta(minutes=changes["duration"])
            conflicts = calendar_service.find_conflicts(
                db, start, end, exclude_ids=calendar_service._existing_event_ids(db, task.id)
            )
            result["after"]["start"] = _iso(start)
            result["after"]["end"] = _iso(end)
            result["after"]["duration"] = changes["duration"]
            if conflicts:
                result["message"] = "与 %d 个日程时间重叠，应用后需要你再确认一次" % len(conflicts)
        if kind == "defer_task" and changes.get("new_due"):
            result["after"]["new_due"] = _iso(changes["new_due"])
        return result

    if kind == "split_task":
        task = db.query(Task).filter(Task.id == target_id, Task.deleted_at.is_(None)).first()
        if not task:
            result["invalid"] = True
            result["message"] = "任务不存在（可能已被删除）"
            return result
        result["target_title"] = task.title
        # before/after 既是给人看的预览，也是执行时的参数（_apply_one 直接读 after），
        # 所以这里必须保持结构完整，不能只留标题字符串。
        result["before"] = {
            "subtasks": [x.title for x in (task.subtasks or []) if x.deleted_at is None]
        }
        result["after"] = {"subtasks": changes["subtasks"]}
        return result

    if kind in ("update_project", "add_milestone", "complete_milestone"):
        project = db.query(Project).filter(Project.id == target_id, Project.deleted_at.is_(None)).first()
        if kind == "complete_milestone":
            milestone = db.query(Milestone).filter(
                Milestone.id == target_id, Milestone.deleted_at.is_(None)
            ).first()
            if not milestone:
                result["invalid"] = True
                result["message"] = "里程碑不存在（可能已被删除）"
                return result
            result["target_title"] = milestone.title
            result["before"] = {"is_done": bool(milestone.is_done)}
            result["after"] = {"is_done": True}
            return result
        if not project:
            result["invalid"] = True
            result["message"] = "项目不存在（可能已被删除）"
            return result
        result["target_title"] = project.name
        result["before"] = {"status": project.status, "due_date": _iso(project.due_date)}
        result["after"] = {
            k: _iso(v) if isinstance(v, (datetime, date)) else v for k, v in changes.items()
        }
        return result

    if kind == "create_event":
        conflicts = calendar_service.find_conflicts(db, changes["start"], changes["start"] + timedelta(minutes=changes["duration"]))
        result["after"]["end"] = _iso(changes["start"] + timedelta(minutes=changes["duration"]))
        if conflicts:
            result["message"] = "与本空间 %d 个日程重叠，执行时会按你的选择直接写入" % len(conflicts)
        return result

    if kind == "delete_event":
        event = db.query(CalendarEvent).filter(
            CalendarEvent.id == target_id, CalendarEvent.deleted_at.is_(None)
        ).first()
        if not event:
            result["invalid"] = True
            result["message"] = "日程不存在（可能已被删除）"
            return result
        result["target_title"] = event.title
        result["before"] = {"start": _iso(event.start), "end": _iso(event.end)}
        return result

    if kind == "move_event":
        event = db.query(CalendarEvent).filter(
            CalendarEvent.id == target_id, CalendarEvent.deleted_at.is_(None)
        ).first()
        if not event:
            result["invalid"] = True
            result["message"] = "日程不存在（可能已被删除）"
            return result
        result["target_title"] = event.title
        result["before"] = {"start": _iso(event.start), "end": _iso(event.end)}
        end = changes["start"] + timedelta(minutes=changes["duration"])
        result["after"] = {"start": _iso(changes["start"]), "end": _iso(end)}
        conflicts = calendar_service.find_conflicts(db, changes["start"], end, exclude_ids=[event.id])
        if conflicts:
            result["message"] = "移动后与 %d 个日程重叠" % len(conflicts)
        return result

    return result


CREATING_KINDS = ("create_task", "create_project")


def _project_space(db, project_id):
    if not project_id:
        return None
    row = db.query(Project).filter(Project.id == project_id, Project.deleted_at.is_(None)).first()
    return row.space if row else None


def _task_space(db, task_id):
    if not task_id:
        return None
    row = db.query(Task).filter(Task.id == task_id, Task.deleted_at.is_(None)).first()
    return row.space if row else None


def resolve_action_spaces(db, actions: List[dict], current_space: Optional[str] = None) -> List[dict]:
    """给每条动作算出空间，挂到 action['space'] 上。

    判定顺序：本地词表 → 用户纠正记录 → 所属项目 → 模型给的 hint。
    模型只有在本地判不出来时才被采信；两边冲突且本地很有把握时，以本地为准并标记冲突。
    已有对象（改任务、排期、完成、延期）跟随对象自身空间，不参与判定。
    """
    rules = space_router.load_rules(db)
    for action in actions:
        kind = action.get("kind")
        if action.get("invalid"):
            continue

        if kind not in CREATING_KINDS:
            obj_space = _task_space(db, action.get("target_id"))
            action["space"] = obj_space or current_space
            action["space_source"] = "object"
            action["space_reason"] = "跟随原对象所在空间"
            action["space_confidence"] = 1.0
            action["space_need_confirm"] = False
            action["space_conflict"] = False
            continue

        changes = action.get("after") or {}
        title = str(changes.get("title") or changes.get("name") or "")
        desc = str(changes.get("description") or changes.get("goal") or "")
        project_space = _project_space(db, changes.get("project_id"))
        verdict = space_router.classify(title, desc, project_space, current_space, rules)

        space = verdict["space"]
        source = "rule"
        reason = verdict["reason"]
        conflict = False
        need_confirm = verdict["need_confirm"]
        hint = action.get("space_hint")

        if space is None and hint:
            # 本地判不出来，模型给了答案 → 采信，但仍标注是模型判的
            space = hint
            source = "ai"
            reason = action.get("space_reason_hint") or "模型判断"
            need_confirm = False
        elif space and hint and hint != space:
            if verdict["confidence"] >= 0.9:
                # 本地证据很硬，模型说反了 → 以本地为准，标出来让人看一眼
                conflict = True
                reason = "%s（模型原本判为%s，已按规则纠正）" % (
                    reason,
                    "工作" if hint == "work" else "生活",
                )
            else:
                space = hint
                source = "ai"
                conflict = True
                need_confirm = True
                reason = "模型判为%s，规则不确定，请确认" % ("工作" if hint == "work" else "生活")

        action["space"] = space
        action["space_source"] = source
        action["space_reason"] = reason
        action["space_confidence"] = verdict["confidence"]
        action["space_need_confirm"] = bool(need_confirm or space is None)
        action["space_conflict"] = conflict
        if verdict.get("signals"):
            action["space_signals"] = verdict["signals"][:3]
    return actions


def space_summary(actions: List[dict]) -> dict:
    """卡片顶部那句「将写入 WorkOS 3 条 · LifeOS 1 条」。"""
    out = {"life": 0, "work": 0, "unclear": 0}
    for action in actions:
        if action.get("invalid"):
            continue
        space = action.get("space")
        if space in ("life", "work"):
            out[space] += 1
        else:
            out["unclear"] += 1
    return out


def normalize_suggestion(db, raw: dict, scene: str, space: Optional[str] = None) -> dict:
    if not isinstance(raw, dict):
        raise AIError("模型返回的不是 JSON 对象")

    def as_list(value, key_name: str) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            out = []
            for item in value:
                if isinstance(item, str):
                    out.append(item)
                elif isinstance(item, dict):
                    out.append(str(item.get("title") or item.get("text") or json.dumps(item, ensure_ascii=False)))
            return out
        return [str(value)]

    recs = []
    for item in raw.get("recommendations") or []:
        if isinstance(item, str):
            recs.append({"title": item, "detail": "", "why": ""})
        elif isinstance(item, dict):
            recs.append(
                {
                    "title": str(item.get("title") or item.get("text") or "")[:200],
                    "detail": str(item.get("detail") or "")[:1000],
                    "why": str(item.get("why") or "")[:600],
                }
            )

    actions = []
    for item in raw.get("proposed_actions") or []:
        if isinstance(item, dict):
            actions.append(validate_action(db, item))

    actions = validate_bundle(db, actions)
    actions = resolve_action_spaces(db, actions, current_space=space)

    return {
        "scene": scene,
        "scene_label": SCENES.get(scene, scene),
        "space": space,
        "space_summary": space_summary(actions),
        "summary": str(raw.get("summary") or "").strip()[:400],
        "observations": as_list(raw.get("observations"), "observations")[:8],
        "recommendations": recs[:8],
        "proposed_actions": actions[:20],
        "affected_items": as_list(raw.get("affected_items"), "affected_items")[:12],
        "warnings": as_list(raw.get("warnings"), "warnings")[:12],
    }


# ---------------- 场景 ----------------


SYSTEM_PROMPT = """你是 Work-Life OS 个人生活管理系统里的规划助手，服务对象是一位在中国工作的上班族。
他的作息：早起上班、12:00-12:30 午休、17:15 下班、晚间有一段自由时间、23:00 前洗漱。
他的核心痛点：工作忙、临时任务多、计划总被打断、英语学习容易被挤掉、休息不足。

工作要求：
1. 只依据给定 JSON 上下文里的事实说话，不要编造不存在的任务、日程或 id。
2. 建议要具体到"做什么、什么时候做、做多久"，不要说"你要更专注"这类空话。
3. 尊重他的个人规则（上下文里的 rules），尤其"每天最多三件核心任务"和"加班后不安排高强度学习"。
4. 计划冲突、时间不够、任务已延期多次这类情况，必须放进 warnings，不要假装没问题。
5. proposed_actions 里只能出现上下文真实存在的 id；没有把握就少给动作。
6. 用中文，语气直接、像同事说话，不要客套。

空间判定（V2.1 新增，硬规则）：
7. 每条 proposed_action 必须额外给出两个字段：
   - space：life 或 work 或 unclear。life 是生活（家庭、健康、家务、社交、学习、个人财务），
     work 是工作（会议、汇报、客户、代码、招聘、行政、出差、公司事务）。
   - space_reason：不超过 20 字，说明为什么归到这个空间。
8. 严禁默认沿用当前对话所在的空间。当前空间只是你正在看的视图，不代表这件事属于它。
9. 一句话里同时有工作和生活的事（例如「明天买菜，另外把周报交了」），必须拆成两条动作，
   各自给各自的 space，不要塞进一条。
10. 看不出来、或者两边都像，就填 unclear，不要猜。填 unclear 比填错好得多。"""

SCENE_TASKS = {
    "daily_plan": "请基于今天的日程负荷与待办，给出今天的执行顺序与时间安排建议。如果有明显排不下的，明确说哪几件建议往后挪。",
    "temp_task": "用户刚接到一个临时任务（见 user_input）。请判断它真实的紧急/重要程度、对今天计划的影响，给出插到哪里、挤掉什么、或延到什么时候的建议。",
    "replan": "今天情况有变（见 user_input，例如加班到很晚、临时外出、精力很差）。请重排剩余时间：明确哪些保留、哪些取消、哪些挪到别的日子。不要把取消的事全挤到明天。",
    "weekly_report": "请基于本周事实生成复盘：先给事实性观察，再给推测性判断（标明是推测），最后给建议。区分清楚，不要混在一起。",
    "chat": "回答用户的问题。如果涉及改动任务或日程，把改动放进 proposed_actions，由用户确认后执行。",
}


def _facts_for_week(db, week_start: date) -> dict:
    """周报的"事实"必须由后端算，不能让模型编。"""
    week_end = week_start + timedelta(days=7)
    start_dt = datetime.combine(week_start, dtime.min)
    end_dt = datetime.combine(week_end, dtime.min)

    done = (
        db.query(Task)
        .filter(
            Task.deleted_at.is_(None),
            Task.status == "done",
            Task.completed_at.isnot(None),
            Task.completed_at >= start_dt,
            Task.completed_at < end_dt,
        )
        .all()
    )
    created = (
        db.query(Task)
        .filter(Task.deleted_at.is_(None), Task.created_at >= start_dt, Task.created_at < end_dt)
        .all()
    )
    deferred = [t for t in created if (t.defer_count or 0) > 0]
    domains = {d.id: d for d in db.query(Domain).all()}

    by_domain: Dict[str, int] = {}
    for t in done:
        name = domains.get(t.domain_id).name if domains.get(t.domain_id) else "未分类"
        by_domain[name] = by_domain.get(name, 0) + (t.actual_duration or t.estimated_duration or 0)

    plan_minutes = sum(t.estimated_duration or 0 for t in done)
    actual_minutes = sum(t.actual_duration or 0 for t in done if t.actual_duration)
    over = [t for t in done if t.actual_duration and t.estimated_duration and t.actual_duration > t.estimated_duration * 1.2]

    return {
        "week_start": week_start.isoformat(),
        "week_end": (week_end - timedelta(days=1)).isoformat(),
        "completed_count": len(done),
        "created_count": len(created),
        "deferred_count": len(deferred),
        "overrun_count": len(over),
        "planned_minutes": plan_minutes,
        "actual_minutes": actual_minutes,
        "minutes_by_domain": by_domain,
        "completed_titles": [t.title for t in done][:20],
    }


def run_scene(
    db,
    scene: str,
    user_input: str = "",
    day: Optional[date] = None,
    week_start: Optional[date] = None,
    space: Optional[str] = None,
) -> dict:
    if scene not in SCENES:
        raise AIError("未知场景", 40000)

    extra: Dict[str, object] = {}
    if scene == "weekly_report":
        ws = week_start or (date.today() - timedelta(days=date.today().weekday() + 7))
        facts = _facts_for_week(db, ws)
        extra["facts"] = facts
        ctx = build_context(db, day=day, space=space)
    else:
        ctx = build_context(db, day=day, space=space)

    user_message = {
        "task": SCENE_TASKS[scene],
        "context": ctx,
        "user_input": user_input,
        "required_output": SCHEMA_HINT,
    }
    if extra.get("facts"):
        user_message["week_facts"] = extra["facts"]

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user_message, ensure_ascii=False)},
    ]
    reply = _request_model(db, messages)
    raw = _parse_json(reply["content"])
    suggestion = normalize_suggestion(db, raw, scene, space=space)

    if extra.get("facts"):
        suggestion["facts"] = extra["facts"]

    # 留痕：会话 + 消息 + 建议
    conv = AiConversation(title=SCENES.get(scene), scene=scene)
    db.add(conv)
    db.flush()
    db.add(AiMessage(conversation_id=conv.id, role="user", content=user_input or SCENE_TASKS[scene]))
    db.add(
        AiMessage(
            conversation_id=conv.id,
            role="assistant",
            content=reply["content"][:8000],
            tokens=reply.get("completion_tokens"),
        )
    )
    payload = dict(suggestion)
    payload["meta"] = {
        "model": reply.get("model"),
        "latency_ms": reply.get("latency_ms"),
        "prompt_tokens": reply.get("prompt_tokens"),
        "completion_tokens": reply.get("completion_tokens"),
        "context_summary": context_summary(ctx),
    }
    row = AiSuggestion(
        conversation_id=conv.id,
        scene=scene,
        space=normalize_space(space),
        payload=json.dumps(payload, ensure_ascii=False),
        status="pending",
    )
    db.add(row)

    if scene == "weekly_report":
        existing = db.query(WeeklyReview).filter(WeeklyReview.week_start == date.fromisoformat(extra["facts"]["week_start"])).first()
        if not existing:
            existing = WeeklyReview(
                week_start=date.fromisoformat(extra["facts"]["week_start"]),
                week_end=date.fromisoformat(extra["facts"]["week_end"]),
            )
            db.add(existing)
        existing.ai_report = json.dumps(payload, ensure_ascii=False)
        existing.data_snapshot = json.dumps(extra["facts"], ensure_ascii=False)

    db.commit()
    db.refresh(row)
    payload["id"] = row.id
    payload["status"] = row.status
    payload["conversation_id"] = conv.id
    return payload


# ---------------- 应用 / 拒绝 ----------------


def get_suggestion(db, suggestion_id: str) -> AiSuggestion:
    row = db.query(AiSuggestion).filter(AiSuggestion.id == suggestion_id).first()
    if not row:
        raise ValueError("建议不存在")
    return row


def suggestion_payload(row: AiSuggestion) -> dict:
    try:
        data = json.loads(row.payload or "{}")
    except Exception:
        data = {}
    data["id"] = row.id
    data["space"] = row.space or data.get("space") or "life"
    data["status"] = row.status
    data["decided_at"] = _iso(row.decided_at)
    data["decision_note"] = row.decision_note
    data["created_at"] = _iso(row.created_at)
    data["conversation_id"] = row.conversation_id
    return data


# 动作类型与「被引用的新建动作」必须匹配，避免把里程碑加到任务上
_REF_RULES = {
    "add_milestone": ("create_project",),
    "schedule_task": ("create_task",),
    "update_task": ("create_task",),
    "complete_task": ("create_task",),
    "defer_task": ("create_task",),
    "split_task": ("create_task",),
}


def validate_bundle(db, actions: List[dict]) -> List[dict]:
    """整批校验：解析 target_index，并拦下「同一对象同一字段被改两次」。

    这一步是跨模块联动的前提：模型可以「先建项目、再用 target_index 给这个项目加里程碑」，
    但也必须接受「引用不存在 / 引用类型不对 / 自相矛盾」的检查。
    """
    for i, action in enumerate(actions):
        if action.get("invalid"):
            continue
        index = action.get("target_index")
        if index is None:
            continue
        index = int(index)
        if index >= i:
            action["invalid"] = True
            action["message"] = "target_index 只能指向本批里更早的动作"
            continue
        ref = actions[index]
        if ref.get("kind") not in CREATE_KINDS:
            action["invalid"] = True
            action["message"] = "target_index 指向的不是新建类动作"
            continue
        if ref.get("invalid"):
            action["invalid"] = True
            action["message"] = "所引用的新建动作本身无效"
            continue
        allowed = _REF_RULES.get(action.get("kind"))
        if allowed and ref.get("kind") not in allowed:
            action["invalid"] = True
            action["message"] = "动作类型与所引用的对象不匹配"
            continue
        action["resolved_ref"] = index
        after = ref.get("after") or {}
        preview = after.get("name") or after.get("title") or after.get("subtasks")
        if isinstance(preview, str):
            action["target_title"] = preview

    seen = {}
    for i, action in enumerate(actions):
        if action.get("invalid") or action.get("target_index") is not None:
            continue
        target = action.get("target_id")
        if not target:
            continue
        for field in (action.get("after") or {}):
            key = (target, field)
            if key in seen:
                action["invalid"] = True
                action["message"] = "与第 %d 条动作改同一个字段，两条会互相覆盖" % (seen[key] + 1)
                break
            seen[key] = i
    return actions


def repair_consistency(db, task_ids: List[str], project_ids: List[str]) -> dict:
    """执行完后统一收口，保证跨模块不会留下不一致：

    - 任务有计划时间但没有日程块 → 补一个块；有计划时间被清空 → 块要删掉
    - 项目里任务变了 → 重算进度
    这一步是「不只是改单一模块」的兜底：即使某条动作半路失败，也不会留下两处对不上的时间。
    """
    fixed = {"tasks": 0, "projects": 0}
    for task_id in dict.fromkeys(task_ids):
        task = db.query(Task).filter(Task.id == task_id, Task.deleted_at.is_(None)).first()
        if not task:
            continue
        try:
            calendar_service.sync_from_task(db, task)
            fixed["tasks"] += 1
        except Exception:
            db.rollback()
    for project_id in dict.fromkeys(project_ids):
        project = db.query(Project).filter(
            Project.id == project_id, Project.deleted_at.is_(None)
        ).first()
        if not project:
            continue
        tasks = db.query(Task).filter(Task.project_id == project.id, Task.deleted_at.is_(None)).all()
        progress = project_service.compute_progress(tasks)
        project.progress_cached = int(progress.get("percent") or 0)
        fixed["projects"] += 1
    db.commit()
    return fixed


def _apply_one(db, action: dict, created: Optional[dict] = None, space: Optional[str] = None) -> dict:
    kind = action["kind"]
    changes = action.get("after") or {}
    created = created if created is not None else {}
    target_id = action.get("target_id")
    if action.get("resolved_ref") is not None:
        target_id = created.get(int(action["resolved_ref"]))
        if not target_id:
            return {"ok": False, "message": "所引用的对象没有建成，这一条无法执行"}

    if kind == "create_task":
        task = task_service.create_task(
            db,
            {
                "title": changes.get("title"),
                "estimated_duration": changes.get("estimated_duration"),
                "due_date": _parse_dt(changes.get("due_date")) if changes.get("due_date") else None,
                "priority": changes.get("priority"),
                "status": "todo",
                "source": "ai",
                # 空间必须由判定结果决定，绝不能默认落回生活空间
                "space": space,
                "description": changes.get("description"),
            },
        )
        return {"ok": True, "message": "已创建任务", "task_id": task.id, "object_id": task.id}

    task = db.query(Task).filter(Task.id == target_id, Task.deleted_at.is_(None)).first() if target_id else None
    if kind in ("update_task", "schedule_task", "complete_task", "defer_task") and not task:
        return {"ok": False, "message": "任务不存在"}

    if kind == "update_task":
        payload = {}
        for key in TASK_FIELDS:
            if key not in changes:
                continue
            value = changes[key]
            if key in ("due_date", "planned_start", "planned_end"):
                payload[key] = _parse_dt(value) if value else None
            else:
                payload[key] = value
        task_service.update_task(db, task, payload)
        return {"ok": True, "message": "已更新任务", "task_id": task.id}

    if kind == "schedule_task":
        start = _parse_dt(changes.get("start"))
        end = _parse_dt(changes.get("end")) or (start + timedelta(minutes=int(changes.get("duration") or 30)))
        status, row, conflicts, message = calendar_service.schedule_task(
            db, task, start=start, end=end, force=True
        )
        if status != "ok":
            return {"ok": False, "message": message}
        return {
            "ok": True,
            "message": "已排入日历（%d 处冲突）" % len(conflicts),
            "task_id": task.id,
            "event_id": row.id if row else None,
        }

    if kind == "complete_task":
        task_service.complete_task(db, task)
        return {"ok": True, "message": "已标记完成", "task_id": task.id}

    if kind == "defer_task":
        new_due = _parse_dt(changes.get("new_due")) if changes.get("new_due") else None
        task_service.defer_task(db, task, new_due=new_due, reason=changes.get("reason"))
        return {"ok": True, "message": "已延期", "task_id": task.id}

    if kind == "move_event":
        event = db.query(CalendarEvent).filter(CalendarEvent.id == target_id, CalendarEvent.deleted_at.is_(None)).first()
        if not event:
            return {"ok": False, "message": "日程不存在"}
        start = _parse_dt(changes.get("start"))
        end = _parse_dt(changes.get("end")) or (start + timedelta(minutes=int(changes.get("duration") or 60)))
        calendar_service.update_event(db, event, {"start": start, "end": end}, force=True)
        return {"ok": True, "message": "已移动日程", "event_id": event.id}

    if kind == "split_task":
        task = db.query(Task).filter(Task.id == target_id, Task.deleted_at.is_(None)).first()
        if not task:
            return {"ok": False, "message": "任务不存在"}
        existing = db.query(Subtask).filter(
            Subtask.task_id == task.id, Subtask.deleted_at.is_(None)
        ).count()
        made = 0
        minutes_total = 0
        all_timed = True
        for offset, item in enumerate(changes.get("subtasks") or []):
            if isinstance(item, dict):
                title = str(item.get("title") or "").strip()
                minutes = item.get("estimated_duration")
            else:
                title, minutes = str(item or "").strip(), None
            if not title:
                continue
            task_service.add_subtask(db, task, title, sort_order=existing + offset)
            made += 1
            if minutes:
                minutes_total += int(minutes)
            else:
                all_timed = False
        # 联动：拆完以后如果任务自己还没估过时，把子任务时长合计写回任务，
        # 免得任务卡片上永远是「未估算」。
        extra = ""
        if made and all_timed and minutes_total and not task.estimated_duration:
            task.estimated_duration = minutes_total
            db.commit()
            extra = "，合计 %d 分钟已写入任务预计耗时" % minutes_total
        return {
            "ok": True,
            "message": "已拆成 %d 个子任务%s" % (made, extra),
            "task_id": task.id,
        }

    if kind == "create_project":
        project = project_service.create_project(
            db,
            {
                "name": changes.get("name"),
                "goal": changes.get("goal"),
                "due_date": _parse_dt(changes["due_date"]) if changes.get("due_date") else None,
                "space": space,
            },
        )
        return {
            "ok": True,
            "message": "已创建项目",
            "project_id": project.id,
            "object_id": project.id,
        }

    if kind == "update_project":
        project = db.query(Project).filter(
            Project.id == target_id, Project.deleted_at.is_(None)
        ).first()
        if not project:
            return {"ok": False, "message": "项目不存在"}
        payload = {}
        for key in ("status", "goal"):
            if key in changes:
                payload[key] = changes[key]
        if changes.get("due_date"):
            payload["due_date"] = _parse_dt(changes["due_date"])
        project_service.update_project(db, project, payload)
        return {"ok": True, "message": "已更新项目", "project_id": project.id}

    if kind == "add_milestone":
        project = db.query(Project).filter(
            Project.id == target_id, Project.deleted_at.is_(None)
        ).first()
        if not project:
            return {"ok": False, "message": "项目不存在"}
        milestone = project_service.add_milestone(
            db,
            project,
            {
                "name": changes.get("title"),
                "due_date": _parse_dt(changes["due_date"]) if changes.get("due_date") else None,
            },
        )
        return {
            "ok": True,
            "message": "已加里程碑",
            "project_id": project.id,
            "milestone_id": milestone.id,
            "object_id": milestone.id,
        }

    if kind == "complete_milestone":
        milestone = db.query(Milestone).filter(
            Milestone.id == target_id, Milestone.deleted_at.is_(None)
        ).first()
        if not milestone:
            return {"ok": False, "message": "里程碑不存在"}
        project = db.query(Project).filter(Project.id == milestone.project_id).first()
        if not project:
            return {"ok": False, "message": "里程碑所属项目不存在"}
        project_service.update_milestone(db, project, milestone.id, {"is_done": True})
        return {"ok": True, "message": "里程碑已完成", "project_id": project.id}

    if kind == "create_event":
        start = _parse_dt(changes.get("start"))
        end = start + timedelta(minutes=int(changes.get("duration") or 60))
        row, conflicts = calendar_service.create_event(
            db,
            {
                "title": changes.get("title"),
                "event_type": changes.get("event_type"),
                "start": start,
                "end": end,
                "source": "ai",
            },
            force=True,
            space=space,
        )
        return {
            "ok": True,
            "message": "已新建日程（与本空间 %d 处重叠）" % len(conflicts or []),
            "event_id": row.id if row else None,
            "object_id": row.id if row else None,
        }

    if kind == "delete_event":
        event = db.query(CalendarEvent).filter(
            CalendarEvent.id == target_id, CalendarEvent.deleted_at.is_(None)
        ).first()
        if not event:
            return {"ok": False, "message": "日程不存在"}
        calendar_service.delete_event(db, event)
        return {"ok": True, "message": "已删除日程", "event_id": target_id}

    return {"ok": False, "message": "未知动作"}


def apply_suggestion(
    db,
    row: AiSuggestion,
    action_ids: List[str],
    space_overrides: Optional[Dict[str, str]] = None,
) -> dict:
    """只应用用户勾选的动作；其余保持不动。全过程留在 payload.audit 里。

    space_overrides: {动作序号: "life"/"work"}，用户在卡片上手动改过的空间。
    带了覆盖值的动作，会把「词 → 空间」记进 space_corrections，下次同类词直接判对。
    """
    data = suggestion_payload(row)
    actions = data.get("proposed_actions") or []
    if not action_ids:
        raise ValueError("请至少选择一条要执行的动作")
    overrides = {str(k): v for k, v in (space_overrides or {}).items() if v in ("life", "work")}

    chosen = []
    for idx in action_ids:
        try:
            pos = int(idx)
        except (TypeError, ValueError):
            raise ValueError("动作序号不合法")
        if pos < 0 or pos >= len(actions):
            raise ValueError("动作序号超出范围")
        chosen.append((pos, actions[pos]))

    # 空间必须先全部确定，再开始写；否则会出现「一半写进工作、一半没写」的烂摊子
    plan = []
    rules = space_router.load_rules(db)
    for pos, action in chosen:
        if action.get("invalid") or action.get("stale"):
            plan.append((pos, action, None))
            continue
        override = overrides.get(str(pos))
        if "space" in action:
            # 新数据：space=None 的意思是「判不出来，必须让人选」，不许兜底
            final_space = override or action.get("space")
        else:
            # 老建议（V2.1 之前生成的）没有 space 字段，只能沿用当时的空间
            final_space = override or row.space
        if final_space not in ("life", "work"):
            raise ValueError("第 %d 条动作还没确定空间，请先选 LifeOS 或 WorkOS" % (pos + 1))
        # 跨空间挂项目：项目属于另一个空间时不允许静默改写
        project_id = (action.get("after") or {}).get("project_id")
        if project_id:
            proj_space = _project_space(db, project_id)
            if proj_space and proj_space != final_space:
                raise ValueError(
                    "第 %d 条动作有冲突：项目属于%s，任务不能放进%s。请改空间，或取消项目关联。"
                    % (pos + 1, "WorkOS" if proj_space == "work" else "LifeOS",
                       "WorkOS" if final_space == "work" else "LifeOS")
                )
        plan.append((pos, action, final_space))

    created = {}
    touched_tasks = []
    touched_projects = []
    results = []
    applied_objects = []
    ok_count = 0
    by_space = {"life": 0, "work": 0}
    learned = []

    for pos, action, final_space in plan:
        if action.get("invalid") or action.get("stale"):
            results.append(
                {
                    "index": pos,
                    "kind": action.get("kind"),
                    "ok": False,
                    "message": "该动作已失效：" + (action.get("message") or "数据已变化"),
                }
            )
            continue

        # 用户改了空间 → 学习这个词，并记录改了什么
        original_space = action.get("space") or row.space
        if final_space != original_space:
            title = str((action.get("after") or {}).get("title") or (action.get("after") or {}).get("name") or "")
            keyword = space_router.pick_keyword(title, rules)
            space_router.learn(db, keyword, final_space)
            if keyword:
                learned.append({"keyword": keyword, "space": final_space})

        try:
            result = _apply_one(db, action, created=created, space=final_space)
        except Exception as exc:  # 单条失败不影响其他条，但会记下来
            result = {"ok": False, "message": str(exc)}
        if result.get("ok") and result.get("object_id"):
            created[pos] = result["object_id"]
        for key in ("task_id",):
            if result.get(key):
                touched_tasks.append(result[key])
        for key in ("project_id",):
            if result.get(key):
                touched_projects.append(result[key])
        result["index"] = pos
        result["kind"] = action.get("kind")
        result["space"] = final_space
        results.append(result)
        if result.get("ok"):
            ok_count += 1
            action["applied"] = True
            action["space"] = final_space
            action["space_source"] = "user" if final_space != original_space else action.get("space_source")
            if final_space in by_space:
                by_space[final_space] += 1
            if action.get("kind") in CREATING_KINDS:
                applied_objects.append(
                    {
                        "kind": action.get("kind"),
                        "id": result.get("task_id") or result.get("project_id"),
                        "title": str((action.get("after") or {}).get("title")
                                     or (action.get("after") or {}).get("name") or "")[:120],
                        "space": final_space,
                    }
                )
        else:
            action["applied"] = False
        action["apply_message"] = result.get("message")

    # 跨模块收口：任务与日程的时间必须对得上，项目进度必须重算
    repair = repair_consistency(db, touched_tasks, touched_projects)

    data["proposed_actions"] = actions
    data["applied_objects"] = (data.get("applied_objects") or []) + applied_objects
    data["apply_summary"] = by_space
    data["learned_keywords"] = (data.get("learned_keywords") or []) + learned
    data["audit"] = data.get("audit") or []
    data["audit"].append(
        {
            "at": _iso(datetime.now()),
            "action_ids": [int(i) for i in action_ids],
            "ok": ok_count,
            "total": len(chosen),
            "by_space": by_space,
            "learned": learned,
            "results": results,
            "repair": repair,
        }
    )
    row.payload = json.dumps(data, ensure_ascii=False)
    # 还没处理、且本来可以执行的动作数：用来区分「已执行」和「部分执行」
    left = [
        a
        for a in actions
        if not a.get("invalid") and not a.get("stale") and not a.get("applied") and a.get("apply_message") is None
    ]
    if ok_count == 0:
        row.status = "failed"
    elif left:
        row.status = "partially_applied"
    else:
        row.status = "applied"
    row.decided_at = datetime.now()
    row.decision_note = "执行 %d / %d 条" % (ok_count, len(chosen))
    if left:
        row.decision_note += "，剩下 %d 条未处理" % len(left)
    db.commit()
    db.refresh(row)

    return {
        "status": row.status,
        "ok": ok_count,
        "total": len(chosen),
        "results": results,
        "repair": repair,
        "by_space": by_space,
        "learned": learned,
    }


def undo_suggestion(db, row: AiSuggestion) -> dict:
    """撤销这条建议新建出来的任务/项目。

    只撤「新建」：改任务、排日程这类改动不回滚（原值已丢，硬回滚风险更大）。
    返回实际撤销数与跳过的原因，不假装全撤干净。
    """
    data = suggestion_payload(row)
    objs = data.get("applied_objects") or []
    if not objs:
        raise ValueError("这条建议没有可撤销的新建对象（只改过已有数据，请手工调整）")

    undone, skipped = 0, 0
    for item in objs:
        if item.get("undone"):
            skipped += 1
            continue
        if item.get("kind") == "create_task":
            task = db.query(Task).filter(Task.id == item.get("id"), Task.deleted_at.is_(None)).first()
            if task:
                task_service.delete_task(db, task)
                undone += 1
            else:
                skipped += 1
        elif item.get("kind") == "create_project":
            project = db.query(Project).filter(
                Project.id == item.get("id"), Project.deleted_at.is_(None)
            ).first()
            if project:
                project_service.delete_project(db, project)
                undone += 1
            else:
                skipped += 1
        item["undone"] = True

    data["applied_objects"] = objs
    data["undone_at"] = _iso(datetime.now())
    data["audit"] = data.get("audit") or []
    data["audit"].append({"at": _iso(datetime.now()), "undo": True, "undone": undone, "skipped": skipped})
    row.payload = json.dumps(data, ensure_ascii=False)
    row.decision_note = ((row.decision_note or "") + "；已撤销 %d 条" % undone)[:300]
    db.commit()
    db.refresh(row)
    return {"undone": undone, "skipped": skipped, "suggestion_id": row.id}


def reject_suggestion(db, row: AiSuggestion, note: Optional[str] = None) -> dict:
    row.status = "rejected"
    row.decided_at = datetime.now()
    row.decision_note = (note or "用户拒绝")[:300]
    db.commit()
    db.refresh(row)
    return suggestion_payload(row)


def list_suggestions(
    db, limit: int = 20, status: Optional[str] = None, space: Optional[str] = None
) -> List[dict]:
    query = db.query(AiSuggestion)
    if space:
        # 建议是带上下文的：工作任务标题不该出现在 LifeOS 里
        query = query.filter(AiSuggestion.space == normalize_space(space))
    if status:
        query = query.filter(AiSuggestion.status == status)
    rows = query.order_by(AiSuggestion.created_at.desc()).limit(max(1, min(limit, 100))).all()
    out = []
    for row in rows:
        data = suggestion_payload(row)
        out.append(
            {
                "id": data.get("id"),
                "scene": data.get("scene"),
                "scene_label": data.get("scene_label") or SCENES.get(data.get("scene") or "", ""),
                "summary": data.get("summary"),
                "status": data.get("status"),
                "action_count": len(data.get("proposed_actions") or []),
                "created_at": data.get("created_at"),
            }
        )
    return out


def list_conversations(db, limit: int = 20) -> List[dict]:
    rows = (
        db.query(AiConversation)
        .filter(AiConversation.deleted_at.is_(None))
        .order_by(AiConversation.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "scene": r.scene,
            "scene_label": SCENES.get(r.scene, r.scene),
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]


def delete_conversation(db, conversation_id: str) -> None:
    row = db.query(AiConversation).filter(AiConversation.id == conversation_id).first()
    if not row:
        raise ValueError("会话不存在")
    row.deleted_at = datetime.now()
    db.commit()


def conversation_messages(db, conversation_id: str) -> List[dict]:
    rows = (
        db.query(AiMessage)
        .filter(AiMessage.conversation_id == conversation_id)
        .order_by(AiMessage.created_at.asc())
        .all()
    )
    return [
        {"id": r.id, "role": r.role, "content": r.content, "created_at": _iso(r.created_at)}
        for r in rows
    ]
