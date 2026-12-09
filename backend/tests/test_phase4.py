# -*- coding: utf-8 -*-
"""Phase 4 验收测试：项目 CRUD、里程碑、真实进度、任务关联、删除不伤数据。"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _project(client, **kwargs):
    payload = {"name": "英语 HR 主题分享考核"}
    payload.update(kwargs)
    r = client.post("/api/v1/projects", json=payload).json()
    assert r["code"] == 0, r
    return r["data"]["id"]


def _task(client, **kwargs):
    payload = {"title": "写讲稿第一段", "status": "todo"}
    payload.update(kwargs)
    r = client.post("/api/v1/tasks", json=payload).json()
    assert r["code"] == 0, r
    return r["data"]


def test_create_and_detail(client):
    pid = _project(client, goal="能脱稿讲 15 分钟", description="考核用")
    r = client.get("/api/v1/projects/" + pid).json()
    assert r["code"] == 0
    d = r["data"]
    assert d["name"] == "英语 HR 主题分享考核"
    assert d["goal"] == "能脱稿讲 15 分钟"
    assert d["status"] == "active"
    assert d["percent"] == 0
    assert d["progress"]["has_tasks"] is False
    assert d["milestones"] == []
    assert d["tasks"] == []


def test_name_required_and_date_order(client):
    bad = client.post("/api/v1/projects", json={"name": "   "}).json()
    assert bad["code"] == 40000
    today = date.today()
    bad2 = client.post(
        "/api/v1/projects",
        json={"name": "日期反了", "start_date": (today + timedelta(days=5)).isoformat(), "due_date": today.isoformat()},
    ).json()
    assert bad2["code"] == 40000
    assert "截止日期" in bad2["message"]


def test_milestones_order_and_complete(client):
    pid = _project(client, name="里程碑测试项目")
    names = ["完成讲稿", "熟悉内容", "发音训练", "分段脱稿", "完整模拟", "正式考核"]
    ids = []
    for n in names:
        r = client.post(
            "/api/v1/projects/" + pid + "/milestones",
            json={"name": n, "due_date": (date.today() + timedelta(days=7)).isoformat()},
        ).json()
        assert r["code"] == 0, r
    detail = client.get("/api/v1/projects/" + pid).json()["data"]
    assert [m["name"] for m in detail["milestones"]] == names
    ids = [m["id"] for m in detail["milestones"]]

    r = client.put(
        "/api/v1/projects/" + pid + "/milestones/" + ids[0], json={"is_done": True}
    ).json()
    assert r["code"] == 0
    ms = r["data"]["milestones"][0]
    assert ms["is_done"] is True
    assert ms["completed_at"]

    # 反向排序
    reversed_ids = list(reversed(ids))
    r = client.post("/api/v1/projects/" + pid + "/milestones/reorder", json={"ids": reversed_ids}).json()
    assert r["code"] == 0
    assert [m["name"] for m in r["data"]["milestones"]] == list(reversed(names))

    # 删除第一个阶段，任务不受影响
    r = client.delete("/api/v1/projects/" + pid + "/milestones/" + ids[0]).json()
    assert r["code"] == 0
    assert len(r["data"]["milestones"]) == len(names) - 1


def test_progress_uses_real_tasks(client):
    pid = _project(client, name="进度测试项目")
    detail = client.get("/api/v1/projects/" + pid).json()["data"]
    mid = client.post(
        "/api/v1/projects/" + pid + "/milestones", json={"name": "第一阶段"}
    ).json()["data"]["milestones"][0]["id"]

    t1 = _task(client, title="任务甲", project_id=pid, milestone_id=mid, estimated_duration=60)
    t2 = _task(client, title="任务乙", project_id=pid, estimated_duration=30)
    assert t1["project_id"] == pid
    assert t1["milestone_id"] == mid

    detail = client.get("/api/v1/projects/" + pid).json()["data"]
    assert detail["progress"]["task_total"] == 2
    assert detail["progress"]["task_done"] == 0
    assert detail["percent"] == 0

    client.post("/api/v1/tasks/" + t1["id"] + "/complete", json={"actual_minutes": 70})
    detail = client.get("/api/v1/projects/" + pid).json()["data"]
    assert detail["progress"]["task_done"] == 1
    assert detail["percent"] == 50
    assert detail["progress"]["done_minutes"] == 60
    assert detail["progress"]["total_minutes"] == 90

    # 取消的任务不计入分母
    client.post("/api/v1/tasks/" + t2["id"] + "/cancel")
    detail = client.get("/api/v1/projects/" + pid).json()["data"]
    assert detail["progress"]["task_total"] == 1
    assert detail["percent"] == 100

    # 里程碑进度按挂载任务算
    ms = [m for m in detail["milestones"] if m["id"] == mid][0]
    assert ms["task_total"] == 1 and ms["task_done"] == 1


def test_status_and_archive_filter(client):
    pid = _project(client, name="归档测试项目")
    r = client.put("/api/v1/projects/" + pid, json={"status": "completed"}).json()
    assert r["code"] == 0
    assert r["data"]["status_label"] == "已完成"

    listed = client.get("/api/v1/projects").json()["data"]
    assert any(p["id"] == pid for p in listed)

    client.put("/api/v1/projects/" + pid, json={"status": "archived"})
    listed = client.get("/api/v1/projects").json()["data"]
    assert not any(p["id"] == pid for p in listed)
    listed2 = client.get("/api/v1/projects", params={"include_archived": "true"}).json()["data"]
    assert any(p["id"] == pid for p in listed2)

    bad = client.put("/api/v1/projects/" + pid, json={"status": "whatever"}).json()
    assert bad["code"] == 40000


def test_delete_project_keeps_tasks(client):
    pid = _project(client, name="待删除项目")
    t = _task(client, title="项目下的任务", project_id=pid)
    bad = client.delete("/api/v1/projects/" + pid).json()
    assert bad["code"] == 40000
    ok = client.delete("/api/v1/projects/" + pid, params={"confirm": "true"}).json()
    assert ok["code"] == 0

    # 任务还在，只是解除了关联
    still = client.get("/api/v1/tasks/" + t["id"]).json()
    assert still["code"] == 0
    assert still["data"]["project_id"] is None


def test_key_dates_and_weekly_load(client):
    pid = _project(client, name="节奏测试项目")
    _task(
        client,
        title="有截止的任务",
        project_id=pid,
        due_date=(date.today() + timedelta(days=3)).isoformat() + "T18:00:00",
        estimated_duration=45,
    )
    mid = client.post(
        "/api/v1/projects/" + pid + "/milestones",
        json={"name": "节点", "due_date": (date.today() + timedelta(days=10)).isoformat()},
    ).json()["data"]["milestones"][0]["id"]
    assert mid

    d = client.get("/api/v1/projects/" + pid).json()["data"]
    kinds = {k["kind"] for k in d["key_dates"]}
    assert "milestone" in kinds and "task" in kinds
    assert len(d["weekly_load"]) >= 1
    assert d["weekly_load"][0]["minutes"] >= 45
