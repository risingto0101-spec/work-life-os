# -*- coding: utf-8 -*-
"""Phase 2 验收测试：任务增删改查、状态机、子任务、耗时、筛选统计、批量操作。

测试使用独立临时数据目录（见 conftest.py），不会污染真实数据。
"""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import SessionLocal
from app.models import Task
from app.services import task_service as svc


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _create(client, **kwargs):
    payload = {"title": "默认任务"}
    payload.update(kwargs)
    r = client.post("/api/v1/tasks", json=payload).json()
    assert r["code"] == 0, r
    return r["data"]


def test_quick_capture_goes_to_inbox(client):
    task = _create(client, title="  记一件小事  ")
    assert task["title"] == "记一件小事"  # 自动去空格
    assert task["status"] == "inbox"
    assert task["source"] == "quick"
    assert task["priority"] == "P2"
    assert task["quadrant"] is None
    assert task["defer_count"] == 0
    assert task["created_at"]


def test_empty_title_rejected(client):
    r = client.post("/api/v1/tasks", json={"title": "   "}).json()
    assert r["code"] != 0
    assert "标题" in r["message"]


def test_invalid_priority_rejected(client):
    r = client.post("/api/v1/tasks", json={"title": "x", "priority": "P9"}).json()
    assert r["code"] != 0
    assert "P0" in r["message"]


def test_update_fields_and_quadrant(client):
    task = _create(client, title="写周报")
    r = client.put(
        "/api/v1/tasks/" + task["id"],
        json={
            "priority": "P1",
            "estimated_duration": 45,
            "quadrant": "q2",
            "description": "把本周进展写清楚",
            "due_date": "2026-12-01T18:00:00",
        },
    ).json()
    assert r["code"] == 0
    data = r["data"]
    assert data["priority"] == "P1"
    assert data["estimated_duration"] == 45
    assert data["quadrant"] == "q2"
    assert data["quadrant_label"] == "重要不紧急"
    assert data["description"] == "把本周进展写清楚"
    assert data["due_date"].startswith("2026-12-01T18:00")

    # 关闭四象限时应回到未分类
    r2 = client.put("/api/v1/tasks/" + task["id"], json={"quadrant": "q4"}).json()
    assert r2["data"]["quadrant"] == "q4"
    assert r2["data"]["urgency"] == 0 and r2["data"]["importance"] == 0


def test_duration_validation(client):
    task = _create(client, title="估时校验")
    r = client.put("/api/v1/tasks/" + task["id"], json={"estimated_duration": -5}).json()
    assert r["code"] != 0
    r2 = client.put("/api/v1/tasks/" + task["id"], json={"estimated_duration": 5000}).json()
    assert r2["code"] != 0


def test_status_flow_and_complete(client):
    task = _create(client, title="走一遍状态机")
    tid = task["id"]

    # inbox -> in_progress 允许
    r = client.post("/api/v1/tasks/%s/start" % tid).json()
    assert r["data"]["status"] == "in_progress"

    # in_progress -> done，并记录实际耗时
    r = client.post("/api/v1/tasks/%s/complete" % tid, json={"actual_minutes": 70}).json()
    assert r["code"] == 0
    assert r["data"]["status"] == "done"
    assert r["data"]["completed_at"]
    assert r["data"]["actual_duration"] == 70

    # 重复完成应被拒绝
    again = client.post("/api/v1/tasks/%s/complete" % tid).json()
    assert again["code"] != 0

    # 已完成不能延期
    defer = client.post("/api/v1/tasks/%s/defer" % tid, json={"reason": "x"}).json()
    assert defer["code"] != 0

    # done -> todo 重新打开后可再次完成
    re_open = client.post("/api/v1/tasks/%s/reopen" % tid).json()
    assert re_open["data"]["status"] == "todo"
    assert re_open["data"]["completed_at"] is None


def test_illegal_transition_blocked(client):
    task = _create(client, title="非法流转", status="done")
    # done -> inbox 不在允许矩阵里
    r = client.put("/api/v1/tasks/" + task["id"], json={"status": "inbox"}).json()
    assert r["code"] != 0
    assert "不能从" in r["message"]


def test_defer_records_reason_and_count(client):
    task = _create(client, title="会被延期两次的事", due_date="2026-11-30T18:00:00")
    tid = task["id"]
    r1 = client.post(
        "/api/v1/tasks/%s/defer" % tid, json={"reason": "临时开会", "new_due": "2026-12-01T18:00:00"}
    ).json()
    assert r1["code"] == 0
    d = r1["data"]
    assert d["status"] == "deferred"
    assert d["defer_count"] == 1
    assert d["defer_reason"] == "临时开会"
    assert d["deferred_from"].startswith("2026-11-30T18:00")
    assert d["last_deferred_at"]
    assert d["due_date"].startswith("2026-12-01T18:00")

    r2 = client.post("/api/v1/tasks/%s/defer" % tid, json={"reason": "还没做完"}).json()
    assert r2["data"]["defer_count"] == 2


def test_cancel_and_reopen(client):
    task = _create(client, title="要取消的任务")
    r = client.post("/api/v1/tasks/%s/cancel" % task["id"]).json()
    assert r["data"]["status"] == "cancelled"
    # cancelled -> inbox 不允许
    bad = client.put("/api/v1/tasks/" + task["id"], json={"status": "inbox"}).json()
    assert bad["code"] != 0
    # cancelled -> todo 允许
    ok = client.post("/api/v1/tasks/%s/reopen" % task["id"]).json()
    assert ok["data"]["status"] == "todo"


def test_subtasks_crud(client):
    task = _create(client, title="带子任务的任务")
    tid = task["id"]

    r = client.post("/api/v1/tasks/%s/subtasks" % tid, json={"title": "拆第一步"}).json()
    assert r["code"] == 0
    assert r["data"]["subtask_total"] == 1
    sid = r["data"]["subtasks"][0]["id"]

    r = client.post("/api/v1/tasks/%s/subtasks" % tid, json={"title": "拆第二步"}).json()
    assert r["data"]["subtask_total"] == 2

    r = client.put("/api/v1/tasks/%s/subtasks/%s" % (tid, sid), json={"is_done": True}).json()
    assert r["data"]["subtask_done"] == 1
    assert r["data"]["subtask_total"] == 2

    r = client.put("/api/v1/tasks/%s/subtasks/%s" % (tid, sid), json={"title": "改名后的第一步"}).json()
    assert any(s["title"] == "改名后的第一步" for s in r["data"]["subtasks"])

    r = client.delete("/api/v1/tasks/%s/subtasks/%s" % (tid, sid)).json()
    assert r["data"]["subtask_total"] == 1
    assert r["data"]["subtask_done"] == 0

    # 空标题应拒绝
    bad = client.post("/api/v1/tasks/%s/subtasks" % tid, json={"title": " "}).json()
    assert bad["code"] != 0


def test_time_entry_accumulates(client):
    task = _create(client, title="计时任务")
    tid = task["id"]
    r = client.post("/api/v1/tasks/%s/time-entries" % tid, json={"minutes": 25}).json()
    assert r["data"]["actual_duration"] == 25
    r = client.post("/api/v1/tasks/%s/time-entries" % tid, json={"minutes": 15}).json()
    assert r["data"]["actual_duration"] == 40

    start = datetime(2026, 11, 30, 9, 0, 0)
    end = start + timedelta(minutes=30)
    r = client.post(
        "/api/v1/tasks/%s/time-entries" % tid,
        json={"start": start.isoformat(), "end": end.isoformat()},
    ).json()
    assert r["data"]["actual_duration"] == 70

    bad = client.post(
        "/api/v1/tasks/%s/time-entries" % tid,
        json={"start": end.isoformat(), "end": start.isoformat()},
    ).json()
    assert bad["code"] != 0


def test_filters(client):
    domain = client.get("/api/v1/domains").json()["data"][0]
    a = _create(client, title="筛选用-高优工作", domain_id=domain["id"], priority="P0", quadrant="q1")
    _create(client, title="筛选用-低优生活", priority="P3")

    r = client.get("/api/v1/tasks", params={"priority": "P0"}).json()
    assert all(item["priority"] == "P0" for item in r["data"]["items"])
    assert any(item["id"] == a["id"] for item in r["data"]["items"])

    r = client.get("/api/v1/tasks", params={"domain_id": domain["id"]}).json()
    assert all(item["domain_id"] == domain["id"] for item in r["data"]["items"])
    assert r["data"]["items"][0]["domain_name"] == domain["name"]

    r = client.get("/api/v1/tasks", params={"q": "高优"}).json()
    assert r["data"]["total"] >= 1
    assert all("高优" in item["title"] for item in r["data"]["items"])

    r = client.get("/api/v1/tasks", params={"quadrant": "q1"}).json()
    assert all(item["quadrant"] == "q1" for item in r["data"]["items"])

    r = client.get("/api/v1/tasks", params={"status": "inbox,todo"}).json()
    assert all(item["status"] in ("inbox", "todo") for item in r["data"]["items"])

    # 无领域筛选
    r = client.get("/api/v1/tasks", params={"domain_id": "none"}).json()
    assert all(item["domain_id"] is None for item in r["data"]["items"])


def test_overdue_detection_and_filter(client):
    yesterday = (date.today() - timedelta(days=1)).strftime("%Y-%m-%dT10:00:00")
    task = _create(client, title="昨天就该做的事", due_date=yesterday)
    assert task["is_overdue"] is True
    assert task["due_bucket"] == "overdue"

    r = client.get("/api/v1/tasks", params={"overdue": True}).json()
    assert any(item["id"] == task["id"] for item in r["data"]["items"])
    assert all(item["is_overdue"] for item in r["data"]["items"])

    # 完成后不再算逾期
    client.post("/api/v1/tasks/%s/complete" % task["id"])
    r2 = client.get("/api/v1/tasks", params={"overdue": True}).json()
    assert all(item["id"] != task["id"] for item in r2["data"]["items"])


def test_sort_smart_puts_in_progress_first(client):
    t = _create(client, title="应该在前面")
    client.post("/api/v1/tasks/%s/start" % t["id"])
    r = client.get("/api/v1/tasks", params={"status": "inbox,todo,in_progress,deferred"}).json()
    statuses = [item["status"] for item in r["data"]["items"]]
    if "in_progress" in statuses and "inbox" in statuses:
        assert statuses.index("in_progress") < statuses.index("inbox")


def test_stats_shape(client):
    r = client.get("/api/v1/tasks/stats").json()
    assert r["code"] == 0
    data = r["data"]
    for key in ("by_status", "quadrants", "open_total", "overdue", "today_due", "completed_today", "inbox"):
        assert key in data
    assert set(data["by_status"].keys()) == set(svc.STATUS_LABEL.keys())
    assert data["max_core_tasks"] >= 1


def test_bulk_actions(client):
    a = _create(client, title="批量-A")
    b = _create(client, title="批量-B")
    c = _create(client, title="批量-C")

    r = client.post("/api/v1/tasks/bulk", json={"ids": [a["id"], b["id"]], "action": "complete"}).json()
    assert r["code"] == 0
    assert r["data"]["ok"] == 2
    assert not r["data"]["failed"]

    r2 = client.post("/api/v1/tasks/bulk", json={"ids": [c["id"]], "action": "cancel"}).json()
    assert r2["data"]["ok"] == 1

    # 重复完成应被计入 failed 而不影响其他项
    r3 = client.post("/api/v1/tasks/bulk", json={"ids": [a["id"]], "action": "complete"}).json()
    assert r3["data"]["ok"] == 0
    assert len(r3["data"]["failed"]) == 1

    r4 = client.post("/api/v1/tasks/bulk", json={"ids": [a["id"], b["id"], c["id"]], "action": "delete"}).json()
    assert r4["code"] == 0
    for tid in (a["id"], b["id"], c["id"]):
        assert client.get("/api/v1/tasks/" + tid).json()["code"] != 0


def test_soft_delete_keeps_rows(client):
    task = _create(client, title="软删除验证")
    assert client.delete("/api/v1/tasks/" + task["id"]).json()["code"] != 0  # 未确认
    assert client.delete("/api/v1/tasks/" + task["id"] + "?confirm=true").json()["code"] == 0
    assert client.get("/api/v1/tasks/" + task["id"]).json()["code"] != 0
    # 数据库里仍有记录，deleted_at 已写入
    db = SessionLocal()
    try:
        row = db.query(Task).filter(Task.id == task["id"]).first()
        assert row is not None and row.deleted_at is not None
    finally:
        db.close()


def test_persistence_across_new_session(client):
    task = _create(client, title="重启后还在的任务", priority="P0", quadrant="q1")
    db = SessionLocal()
    try:
        row = db.query(Task).filter(Task.id == task["id"]).first()
        assert row is not None
        assert row.title == "重启后还在的任务"
        assert row.priority == "P0"
        assert row.importance == 1
    finally:
        db.close()


def test_dashboard_reflects_tasks(client):
    task = _create(client, title="今天仪表盘应出现我", due_date=datetime.now().replace(microsecond=0).isoformat())
    r = client.get("/api/v1/dashboard/summary").json()
    assert r["code"] == 0
    ids = [item["id"] for item in r["data"]["tasks"]]
    assert task["id"] in ids
    assert r["data"]["counts"]["open_tasks"] >= 1


def test_projects_options_endpoint(client):
    r = client.get("/api/v1/projects").json()
    assert r["code"] == 0
    assert isinstance(r["data"], list)
