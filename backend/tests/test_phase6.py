# -*- coding: utf-8 -*-
"""Phase 6 验收测试：LifeOS / WorkOS 空间隔离、跨空间脱敏、AI 跨模块联动。

重点验证两件事：
1. 另一个空间的安排只剩「被占用」，标题/类型/领域一个字都不能漏；
2. AI 一次改多个模块时，任务与日程的时间必须对得上，项目进度要重算。
"""
import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import ai_service

LIFE = {"X-Space": "life"}
WORK = {"X-Space": "work"}
TODAY = date.today()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _at(hour, minute=0, day_offset=0):
    base = datetime.combine(TODAY + timedelta(days=day_offset), datetime.min.time())
    return base + timedelta(hours=hour, minutes=minute)


def _task(client, title, space="life", **kw):
    payload = {"title": title, "status": "todo", "estimated_duration": 45, "priority": "P2"}
    payload.update(kw)
    return client.post("/api/v1/tasks", json=payload, headers=LIFE if space == "life" else WORK).json()["data"]


def _event(client, title, start, end, space="life", event_type="work"):
    body = {
        "title": title,
        "event_type": event_type,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    return client.post(
        "/api/v1/calendar/events", json=body, headers=LIFE if space == "life" else WORK
    ).json()


def test_tasks_are_isolated_between_spaces(client):
    life_task = _task(client, "只在生活空间的事", space="life")
    work_task = _task(client, "只在工作空间的事", space="work")

    life_items = client.get("/api/v1/tasks", headers=LIFE).json()["data"]["items"]
    work_items = client.get("/api/v1/tasks", headers=WORK).json()["data"]["items"]

    life_titles = [t["title"] for t in life_items]
    work_titles = [t["title"] for t in work_items]
    assert "只在生活空间的事" in life_titles and "只在工作空间的事" not in life_titles
    assert "只在工作空间的事" in work_titles and "只在生活空间的事" not in work_titles
    assert life_task["space"] == "life" and work_task["space"] == "work"


def test_stats_are_per_space(client):
    _task(client, "生活事项", space="life")
    _task(client, "工作事项", space="work")
    life_total = client.get("/api/v1/tasks/stats", headers=LIFE).json()["data"]["open_total"]
    work_total = client.get("/api/v1/tasks/stats", headers=WORK).json()["data"]["open_total"]
    assert life_total >= 1 and work_total >= 1


def test_calendar_masks_other_space_details(client):
    _event(client, "季度评审会", _at(9), _at(10, 30), space="work")
    data = client.get("/api/v1/calendar/day", params={"date": TODAY.isoformat()}, headers=LIFE).json()["data"]

    masked = [e for e in data["events"] if e.get("masked")]
    assert masked, "生活空间里应当看到一块「被占用」"
    block = masked[0]
    assert block["title"] == "该时间段已被占用"
    assert block["space"] == "work"
    # 关键：任何详情都不能漏出去
    assert block["note"] is None
    assert block["domain_id"] is None
    assert block["domain_name"] is None
    assert block["task_id"] is None
    assert "评审" not in json.dumps(block, ensure_ascii=False)


def test_work_space_sees_own_details_and_masks_life(client):
    _event(client, "看牙医", _at(15), _at(16), space="life", event_type="life")
    data = client.get("/api/v1/calendar/day", params={"date": TODAY.isoformat()}, headers=WORK).json()["data"]

    own = [e for e in data["events"] if not e.get("masked") and e["space"] == "work"]
    masked = [e for e in data["events"] if e.get("masked")]
    assert any("季度评审会" == e["title"] for e in own)
    assert all("牙医" not in e["title"] for e in data["events"]), "另一空间的私事不能出现在工作空间"
    assert masked


def test_cross_space_overlap_allowed_with_hint(client):
    """跨空间可以共用一个时段，只给提示，不返回 40901。"""
    day = TODAY + timedelta(days=3)
    work_event = _event(client, "跨空间会议", _at(10, 0, 3), _at(11, 0, 3), space="work")
    assert work_event["code"] == 0

    r = client.post(
        "/api/v1/calendar/events",
        json={
            "title": "跨空间私事",
            "event_type": "life",
            "start": _at(10, 30, 3).isoformat(),
            "end": _at(11, 30, 3).isoformat(),
        },
        headers=LIFE,
    ).json()
    assert r["code"] == 0, r
    assert len(r["data"]["cross_space"]) == 1
    assert r["data"]["cross_space"][0]["space"] == "work"
    assert "占用" in r["message"]
    assert day  # 保持日期变量被使用


def test_same_space_conflict_still_blocks(client):
    day = TODAY + timedelta(days=4)
    first = _event(client, "本空间会议", _at(9, 0, 4), _at(10, 0, 4), space="life", event_type="study")
    assert first["code"] == 0

    r = client.post(
        "/api/v1/calendar/events",
        json={
            "title": "撞车",
            "event_type": "study",
            "start": _at(9, 30, 4).isoformat(),
            "end": _at(10, 30, 4).isoformat(),
        },
        headers=LIFE,
    ).json()
    assert r["code"] == 40901
    assert r["data"]["requires_confirm"] is True
    assert day


def test_unscheduled_list_is_per_space(client):
    _task(client, "生活待安排", space="life")
    _task(client, "工作待安排", space="work")
    life = client.get("/api/v1/calendar/unscheduled", headers=LIFE).json()["data"]
    work = client.get("/api/v1/calendar/unscheduled", headers=WORK).json()["data"]
    assert all(t["title"] != "工作待安排" for t in life)
    assert all(t["title"] != "生活待安排" for t in work)


def test_template_blocks_visible_in_both_spaces(client):
    start = TODAY + timedelta(days=6)
    client.post(
        "/api/v1/calendar/template",
        json={"start_date": start.isoformat(), "end_date": start.isoformat()},
        headers=LIFE,
    )
    for headers in (LIFE, WORK):
        data = client.get(
            "/api/v1/calendar/day", params={"date": start.isoformat()}, headers=headers
        ).json()["data"]
        assert any(e["space"] == "shared" and not e.get("masked") for e in data["events"]), headers


def test_projects_are_isolated(client):
    client.post("/api/v1/projects", json={"name": "生活项目"}, headers=LIFE)
    client.post("/api/v1/projects", json={"name": "工作项目"}, headers=WORK)
    life = [p["name"] for p in client.get("/api/v1/projects", headers=LIFE).json()["data"]]
    work = [p["name"] for p in client.get("/api/v1/projects", headers=WORK).json()["data"]]
    assert "生活项目" in life and "工作项目" not in life
    assert "工作项目" in work and "生活项目" not in work


# ---------------- AI：跨模块联动 ----------------


def _canned(actions, summary="测试结论"):
    def _fake(db, messages, json_mode=True):
        body = {
            "summary": summary,
            "observations": ["今天排了几件事"],
            "recommendations": [{"title": "先做要紧的", "detail": "上午做完", "why": "截止最近"}],
            "proposed_actions": actions,
            "affected_items": [],
            "warnings": [],
        }
        return {
            "content": json.dumps(body, ensure_ascii=False),
            "latency_ms": 100,
            "prompt_tokens": 500,
            "completion_tokens": 200,
            "model": "deepseek-chat",
        }

    return _fake


@pytest.fixture()
def ai_ready(monkeypatch):
    from app.services.settings_service import load_secrets, save_secrets

    original = load_secrets()
    data = dict(original)
    data["api_key"] = "sk-test-space-key"
    save_secrets(data)
    yield
    save_secrets(original)


def test_ai_bundle_links_new_project_and_milestone(client, monkeypatch, ai_ready):
    actions = [
        {"kind": "create_project", "reason": "先把事情立起来", "changes": {"name": "秋季健身计划", "goal": "每周三次"}},
        {"kind": "add_milestone", "target_index": 0, "reason": "先定两个月后的节点", "changes": {"title": "体测复测"}},
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))

    data = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}, headers=LIFE).json()["data"]
    assert data["space"] == "life"
    milestone_action = data["proposed_actions"][1]
    assert milestone_action["invalid"] is False
    assert milestone_action["resolved_ref"] == 0
    assert milestone_action["target_title"] == "秋季健身计划"

    applied = client.post(
        "/api/v1/ai/suggestions/" + data["id"] + "/apply",
        json={"action_ids": [0, 1], "spaces": {"0": "life", "1": "life"}},
        headers=LIFE,
    ).json()["data"]
    assert applied["ok"] == 2

    projects = client.get("/api/v1/projects", headers=LIFE).json()["data"]
    project = [p for p in projects if p["name"] == "秋季健身计划"][0]
    detail = client.get("/api/v1/projects/" + project["id"], headers=LIFE).json()["data"]
    assert len(detail["milestones"]) == 1
    assert detail["milestones"][0]["name"] == "体测复测"


def test_ai_split_task_creates_subtasks(client, monkeypatch, ai_ready):
    task = _task(client, "准备季度汇报", space="work", estimated_duration=None)
    actions = [
        {
            "kind": "split_task",
            "target_id": task["id"],
            "reason": "一次做不完，拆成三步",
            "changes": {
                "subtasks": [
                    {"title": "整理数据", "estimated_duration": 30},
                    {"title": "写提纲", "estimated_duration": 40},
                    {"title": "做页面", "estimated_duration": 50},
                ]
            },
        }
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))

    data = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}, headers=WORK).json()["data"]
    action = data["proposed_actions"][0]
    assert action["invalid"] is False
    assert len(action["after"]["subtasks"]) == 3

    applied = client.post(
        "/api/v1/ai/suggestions/" + data["id"] + "/apply",
        json={"action_ids": [0]},
        headers=WORK,
    ).json()
    assert applied["code"] == 0, applied
    assert applied["data"]["results"][0]["ok"] is True, applied["data"]["results"][0]

    detail = client.get("/api/v1/tasks/" + task["id"], headers=WORK).json()["data"]
    titles = [s["title"] for s in detail["subtasks"]]
    assert titles == ["整理数据", "写提纲", "做页面"]
    assert detail["subtask_total"] == 3
    # 联动：任务本身没估过时，子任务时长合计写回任务
    assert detail["estimated_duration"] == 120


def test_ai_bundle_blocks_duplicate_field_edit(client, monkeypatch, ai_ready):
    task = _task(client, "重复改优先级", space="life")
    actions = [
        {"kind": "update_task", "target_id": task["id"], "changes": {"priority": "P1"}},
        {"kind": "update_task", "target_id": task["id"], "changes": {"priority": "P0"}},
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))
    data = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}, headers=LIFE).json()["data"]

    second = data["proposed_actions"][1]
    assert second["invalid"] is True
    assert "互相覆盖" in second["message"]


def test_ai_schedule_keeps_task_and_event_in_sync(client, monkeypatch, ai_ready):
    task = _task(client, "写方案", space="work", estimated_duration=60)
    actions = [
        {
            "kind": "schedule_task",
            "target_id": task["id"],
            "changes": {"start": _at(14, 0, 8).isoformat(), "duration": 60},
        }
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))
    data = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}, headers=WORK).json()["data"]
    applied = client.post(
        "/api/v1/ai/suggestions/" + data["id"] + "/apply", json={"action_ids": [0]}, headers=WORK
    ).json()["data"]
    assert applied["ok"] == 1
    assert applied["repair"]["tasks"] >= 1

    detail = client.get("/api/v1/tasks/" + task["id"], headers=WORK).json()["data"]
    assert detail["planned_start"].endswith("14:00:00")

    day = client.get(
        "/api/v1/calendar/day", params={"date": (TODAY + timedelta(days=8)).isoformat()}, headers=WORK
    ).json()["data"]
    own = [e for e in day["events"] if e.get("task_id") == task["id"]]
    assert own and own[0]["start"].endswith("14:00:00")
    assert own[0]["space"] == "work"


def test_ai_context_excludes_other_space(client, monkeypatch, ai_ready):
    _task(client, "只属于生活的私事", space="life")
    ctx = client.get("/api/v1/ai/context-preview", params={"scene": "daily_plan"}, headers=WORK).json()["data"]
    dumped = json.dumps(ctx, ensure_ascii=False)
    assert "只属于生活的私事" not in dumped
    assert ctx["summary"]["tasks"] >= 0

def test_ai_suggestions_are_isolated_between_spaces(client, monkeypatch, ai_ready):
    """建议卡片带着上下文（任务标题），不能串到另一个空间去。"""
    _task(client, "工作空间的建议对象", space="work")
    actions = [{"kind": "create_task", "changes": {"title": "由工作建议创建的任务"}}]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))
    data = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}, headers=WORK).json()["data"]
    assert data["space"] == "work"

    work_ids = [s["id"] for s in client.get("/api/v1/ai/suggestions", headers=WORK).json()["data"]]
    life_ids = [s["id"] for s in client.get("/api/v1/ai/suggestions", headers=LIFE).json()["data"]]
    assert data["id"] in work_ids
    assert data["id"] not in life_ids

def test_task_can_move_between_spaces(client):
    """建错空间可以搬：搬完任务和它的日程块都跟着走。"""
    task = _task(client, "建错空间的任务", space="work")
    # 先排到日历上：排期后任务与日程块是同一个对象，搬空间要一起走
    sized = client.put(
        "/api/v1/tasks/" + task["id"],
        json={"planned_start": _at(16, 0, 11).isoformat(), "planned_end": _at(17, 0, 11).isoformat()},
        headers=WORK,
    ).json()
    assert sized["code"] == 0, sized

    moved = client.put("/api/v1/tasks/" + task["id"], json={"space": "life"}, headers=LIFE).json()
    assert moved["code"] == 0, moved

    life_ids = [t["id"] for t in client.get("/api/v1/tasks", headers=LIFE).json()["data"]["items"]]
    work_ids = [t["id"] for t in client.get("/api/v1/tasks", headers=WORK).json()["data"]["items"]]
    assert task["id"] in life_ids and task["id"] not in work_ids

    day = client.get(
        "/api/v1/calendar/day", params={"date": (TODAY + timedelta(days=11)).isoformat()}, headers=LIFE
    ).json()["data"]
    mine = [e for e in day["events"] if e.get("task_id") == task["id"]]
    assert mine and mine[0].get("masked") is not True and mine[0]["space"] == "life"


def test_task_cannot_leave_project_space(client):
    """任务挂着别的空间的项目时，不允许直接搬走，避免把项目名带过去。"""
    project = client.post(
        "/api/v1/projects", json={"name": "生活空间的项目", "space": "life"}, headers=LIFE
    ).json()["data"]
    task = _task(client, "挂在项目下的任务", space="life", project_id=project["id"])

    r = client.put("/api/v1/tasks/" + task["id"], json={"space": "work"}, headers=LIFE).json()
    assert r["code"] == 40000, r
    assert "项目" in r["message"]

