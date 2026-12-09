# -*- coding: utf-8 -*-
"""Phase 5 验收测试：建议生成、后端校验、逐条确认后才执行、拒绝、审计、Key 不外泄、失败降级。

不联网：把 _request_model 换成固定返回，验证的是"模型说了什么之后，后端怎么把关"。
"""
import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import ai_service
from app.services.settings_service import load_secrets, save_secrets


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module", autouse=True)
def fake_key():
    """给一份假 Key，让 availability 通过；测试结束删掉，避免影响别的用例。"""
    original = load_secrets()
    data = dict(original)
    data["api_key"] = "sk-test-secret-should-never-leak"
    save_secrets(data)
    yield
    save_secrets(original)


def _task(client, **kwargs):
    payload = {"title": "AI 测试任务", "status": "todo", "estimated_duration": 45, "priority": "P2"}
    payload.update(kwargs)
    return client.post("/api/v1/tasks", json=payload).json()["data"]


def _canned(actions, summary="测试结论", facts=None):
    def _fake(db, messages, json_mode=True):
        body = {
            "summary": summary,
            "observations": ["今天排了 3 件事"],
            "recommendations": [{"title": "先做讲稿", "detail": "19:30 专注 50 分钟", "why": "截止最近"}],
            "proposed_actions": actions,
            "affected_items": ["今晚自由时间"],
            "warnings": ["周四可能加班"],
        }
        if facts:
            body["facts_from_model"] = facts
        return {
            "content": json.dumps(body, ensure_ascii=False),
            "latency_ms": 120,
            "prompt_tokens": 800,
            "completion_tokens": 260,
            "model": "deepseek-chat",
        }

    return _fake


def test_status_without_leaking_key(client):
    r = client.get("/api/v1/ai/status").json()
    assert r["code"] == 0
    assert r["data"]["configured"] is True
    assert r["data"]["available"] is True
    assert "sk-test-secret" not in json.dumps(r, ensure_ascii=False)


def test_context_preview_reports_scope(client):
    r = client.get("/api/v1/ai/context-preview").json()
    assert r["code"] == 0
    assert set(["tasks", "today_events", "projects"]).issubset(set(r["data"]["summary"].keys()))
    assert isinstance(r["data"]["scope"], list)


def test_daily_plan_validates_actions(client, monkeypatch):
    t1 = _task(client, title="写英语讲稿", priority="P2")
    t2 = _task(client, title="整理报销单", priority="P1")

    actions = [
        {
            "kind": "update_task",
            "target_id": t1["id"],
            "reason": "截止最近，应该提优先级",
            "changes": {"priority": "P0"},
        },
        {
            "kind": "schedule_task",
            "target_id": t2["id"],
            "reason": "今晚顺手做掉",
            "changes": {"start": (datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=20)).isoformat(), "duration": 25},
        },
        {"kind": "create_task", "reason": "别忘了", "changes": {"title": "给讲师发确认邮件", "estimated_duration": 15}},
        {"kind": "update_task", "target_id": "does-not-exist", "changes": {"priority": "P0"}},
        {"kind": "schedule_task", "target_id": t1["id"], "changes": {"duration": 30}},
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))

    r = client.post("/api/v1/ai/daily-plan", json={"message": ""}).json()
    assert r["code"] == 0, r
    data = r["data"]
    assert data["summary"] == "测试结论"
    assert len(data["proposed_actions"]) == 5

    ok, bad, no_start, missing = data["proposed_actions"][0], data["proposed_actions"][3], data["proposed_actions"][4], None
    assert ok["kind"] == "update_task"
    assert ok["before"]["priority"] == "P2"
    assert ok["after"]["priority"] == "P0"
    assert ok["invalid"] is False
    assert bad["invalid"] is True and "不存在" in bad["message"]
    assert no_start["invalid"] is True
    # 排期动作带上了冲突提示字段（没冲突时为空串）
    assert data["proposed_actions"][1]["after"]["end"]

    # 建议本身不能改数据
    detail = client.get("/api/v1/tasks/" + t1["id"]).json()["data"]
    assert detail["priority"] == "P2"
    assert "sk-test-secret" not in json.dumps(data, ensure_ascii=False)


def test_apply_only_selected_actions(client, monkeypatch):
    t1 = _task(client, title="待提高优先级", priority="P2")
    actions = [
        {"kind": "update_task", "target_id": t1["id"], "changes": {"priority": "P1"}},
        {"kind": "create_task", "changes": {"title": "AI 新建的关联任务", "estimated_duration": 20}},
        {"kind": "complete_task", "target_id": t1["id"]},
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))
    gen = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    sid = gen["data"]["id"]

    applied = client.post("/api/v1/ai/suggestions/" + sid + "/apply", json={"action_ids": [0, 1], "spaces": {"1": "life"}}).json()
    assert applied["code"] == 0, applied
    assert applied["data"]["ok"] == 2
    assert applied["data"]["total"] == 2

    detail = client.get("/api/v1/tasks/" + t1["id"]).json()["data"]
    assert detail["priority"] == "P1"
    assert detail["status"] == "todo"  # 第 3 条没勾，不能生效

    listed = client.get("/api/v1/tasks", params={"q": "AI 新建的关联任务"}).json()["data"]["items"]
    assert len(listed) == 1

    after = client.get("/api/v1/ai/suggestions/" + sid).json()["data"]
    # 3 条可选动作只执行了 2 条，还剩 1 条没处理，状态必须是「部分执行」
    assert after["status"] == "partially_applied"
    assert "剩下 1 条未处理" in after["decision_note"]
    assert after["audit"][0]["ok"] == 2
    assert after["decided_at"]


def test_apply_requires_selection(client, monkeypatch):
    monkeypatch.setattr(ai_service, "_request_model", _canned([]))
    gen = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    sid = gen["data"]["id"]
    r = client.post("/api/v1/ai/suggestions/" + sid + "/apply", json={"action_ids": []}).json()
    assert r["code"] == 40000
    assert "至少选择" in r["message"]


def test_stale_action_is_blocked(client, monkeypatch):
    t = _task(client, title="会被并发改动", priority="P3")
    actions = [
        {
            "kind": "update_task",
            "target_id": t["id"],
            "before": {"priority": "P2"},  # 模型以为还是 P2
            "changes": {"priority": "P0"},
        }
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))
    gen = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    action = gen["data"]["proposed_actions"][0]
    assert action["stale"] is True
    assert "旧值已变" in action["message"]

    r = client.post("/api/v1/ai/suggestions/" + gen["data"]["id"] + "/apply", json={"action_ids": [0]}).json()
    assert r["code"] == 0
    assert r["data"]["ok"] == 0
    assert "已失效" in r["data"]["results"][0]["message"]
    # 数据没被改
    assert client.get("/api/v1/tasks/" + t["id"]).json()["data"]["priority"] == "P3"


def test_reject_changes_nothing(client, monkeypatch):
    t = _task(client, title="拒绝测试", priority="P2")
    actions = [{"kind": "update_task", "target_id": t["id"], "changes": {"priority": "P0"}}]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))
    gen = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    r = client.post("/api/v1/ai/suggestions/" + gen["data"]["id"] + "/reject", json={"note": "不想改"}).json()
    assert r["code"] == 0
    assert r["data"]["status"] == "rejected"
    assert client.get("/api/v1/tasks/" + t["id"]).json()["data"]["priority"] == "P2"


def test_invalid_json_does_not_write(client, monkeypatch):
    before = len(client.get("/api/v1/ai/suggestions").json()["data"])

    def _bad(db, messages, json_mode=True):
        return {"content": "我觉得你应该早点睡。", "latency_ms": 90, "model": "x"}

    monkeypatch.setattr(ai_service, "_request_model", _bad)
    r = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    assert r["code"] == 50301
    assert "JSON" in r["message"]
    after = len(client.get("/api/v1/ai/suggestions").json()["data"])
    assert after == before


def test_not_configured_degrades(client, monkeypatch):
    save_secrets({})
    r = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    assert r["code"] == 50301
    assert "API Key" in r["message"]
    # 基础功能照常
    assert client.get("/api/v1/tasks/stats").json()["code"] == 0
    # 临时任务即使 AI 不可用也要记录成功
    t = client.post("/api/v1/ai/temp-task", json={"text": "领导让我今天整理招聘报告"}).json()
    assert t["code"] == 0
    assert t["data"]["created_task_id"]
    assert "已记录" in t["message"]

    # 恢复假 Key，后面的用例还要用
    data = load_secrets()
    data["api_key"] = "sk-test-secret-should-never-leak"
    save_secrets(data)


def test_temp_task_creates_inbox_item(client, monkeypatch):
    seen = {}

    def _fake(db, messages, json_mode=True):
        payload = json.loads(messages[-1]["content"])
        seen["context"] = payload.get("context")
        seen["user_input"] = payload.get("user_input")
        return {
            "content": json.dumps(
                {
                    "summary": "这个临时任务确实紧急，建议插到 15:00",
                    "observations": ["今天已排 3 小时"],
                    "recommendations": [],
                    "proposed_actions": [],
                    "affected_items": ["下午的工作块"],
                    "warnings": ["今晚学习时间可能被挤掉"],
                },
                ensure_ascii=False,
            ),
            "latency_ms": 100,
            "model": "deepseek-chat",
        }

    monkeypatch.setattr(ai_service, "_request_model", _fake)
    r = client.post("/api/v1/ai/temp-task", json={"text": "领导临时安排我整理招聘报告，两小时，今天要"}).json()
    assert r["code"] == 0
    assert r["data"]["created_task_id"]
    assert "招聘报告" in seen["user_input"]
    assert seen["context"]["tasks"] is not None

    task = client.get("/api/v1/tasks/" + r["data"]["created_task_id"]).json()["data"]
    assert task["status"] == "inbox"
    assert task["source"] == "temp"


def test_weekly_report_separates_facts(client, monkeypatch):
    monkeypatch.setattr(
        ai_service,
        "_request_model",
        _canned(
            [
                {
                    "kind": "create_task",
                    "changes": {"title": "下周补一次完整模拟", "estimated_duration": 60},
                }
            ],
            summary="这周完成 2 项，英语被挤掉两次",
        ),
    )
    r = client.post("/api/v1/ai/weekly-report", json={}).json()
    assert r["code"] == 0, r
    facts = r["data"]["facts"]
    assert "completed_count" in facts
    assert "minutes_by_domain" in facts
    assert facts["week_start"]
    # 事实由后端算，模型只负责解读
    assert r["data"]["observations"]
    assert r["data"]["recommendations"]


def test_conversations_list_and_delete(client, monkeypatch):
    monkeypatch.setattr(ai_service, "_request_model", _canned([]))
    gen = client.post("/api/v1/ai/run", json={"scene": "daily_plan"}).json()
    cid = gen["data"]["conversation_id"]
    convs = client.get("/api/v1/ai/conversations").json()["data"]
    assert any(c["id"] == cid for c in convs)
    msgs = client.get("/api/v1/ai/conversations/" + cid).json()["data"]
    assert any(m["role"] == "assistant" for m in msgs)
    assert "sk-test-secret" not in json.dumps(msgs, ensure_ascii=False)

    d = client.delete("/api/v1/ai/conversations/" + cid).json()
    assert d["code"] == 0
    convs2 = client.get("/api/v1/ai/conversations").json()["data"]
    assert not any(c["id"] == cid for c in convs2)

def test_schedule_action_accepts_end_instead_of_duration(client, monkeypatch):
    """模型常见写法是给 start + end，没写 duration；不能静默按 30 分钟排。"""
    t = _task(client, title="整理季度复盘数据", estimated_duration=90)
    base = datetime.combine(date.today(), datetime.min.time())
    actions = [
        {
            "kind": "schedule_task",
            "target_id": t["id"],
            "reason": "上午做完",
            "changes": {"start": (base + timedelta(hours=10)).isoformat(), "end": (base + timedelta(hours=11, minutes=30)).isoformat()},
        },
        {
            "kind": "schedule_task",
            "target_id": t["id"],
            "reason": "结束早于开始，应该被拦",
            "changes": {"start": (base + timedelta(hours=14)).isoformat(), "end": (base + timedelta(hours=13)).isoformat()},
        },
    ]
    monkeypatch.setattr(ai_service, "_request_model", _canned(actions))

    data = client.post("/api/v1/ai/daily-plan", json={"message": ""}).json()["data"]
    good, bad = data["proposed_actions"][0], data["proposed_actions"][1]
    assert good["invalid"] is False
    assert good["after"]["duration"] == 90
    assert good["after"]["end"].endswith("11:30:00")
    assert bad["invalid"] is True
    assert "晚于" in bad["message"]
