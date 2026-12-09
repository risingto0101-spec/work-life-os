# -*- coding: utf-8 -*-
"""Phase 3 验收测试：日历时间块、任务排期、冲突检测（不静默覆盖）、作息模板、负荷计算、双向同步。"""
from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _mk_task(client, **kwargs):
    payload = {"title": "日历测试任务", "status": "todo", "estimated_duration": 60}
    payload.update(kwargs)
    r = client.post("/api/v1/tasks", json=payload).json()
    assert r["code"] == 0, r
    return r["data"]


def _mk_event(client, start, end, **kwargs):
    payload = {"title": "测试日程", "start": start.isoformat(), "end": end.isoformat(), "event_type": "work"}
    payload.update(kwargs)
    return client.post("/api/v1/calendar/events", json=payload).json()


TM = datetime.combine(date.today() + timedelta(days=1), time(9, 0))


def test_create_event_ok(client):
    r = _mk_event(client, TM, TM + timedelta(minutes=60))
    assert r["code"] == 0, r
    ev = r["data"]
    assert ev["event_type"] == "work"
    assert ev["duration_minutes"] == 60
    assert ev["color"].startswith("#")
    assert ev["source"] == "manual"
    assert ev["has_conflict"] is False


def test_invalid_time_window_rejected(client):
    r = _mk_event(client, TM + timedelta(minutes=60), TM)
    assert r["code"] == 40000
    assert "结束时间必须晚于开始时间" in r["message"]


def test_unknown_event_type_rejected(client):
    r = _mk_event(client, TM + timedelta(hours=6), TM + timedelta(hours=7), event_type="party")
    assert r["code"] == 40000


def test_conflict_requires_confirm_and_does_not_write(client):
    r = _mk_event(client, TM + timedelta(minutes=30), TM + timedelta(minutes=90), title="撞车日程")
    assert r["code"] == 40901, r
    assert r["data"]["requires_confirm"] is True
    assert len(r["data"]["conflicts"]) == 1
    assert r["data"]["conflicts"][0]["minutes"] == 30

    # 没确认前不应该写入
    day = date.today() + timedelta(days=1)
    listing = client.get("/api/v1/calendar/day", params={"date": day.isoformat()}).json()["data"]
    titles = [e["title"] for e in listing["events"]]
    assert "撞车日程" not in titles


def test_conflict_forced_when_confirmed(client):
    r = _mk_event(
        client,
        TM + timedelta(minutes=30),
        TM + timedelta(minutes=90),
        title="撞车日程",
        force=True,
    )
    assert r["code"] == 0, r
    day = date.today() + timedelta(days=1)
    listing = client.get("/api/v1/calendar/day", params={"date": day.isoformat()}).json()["data"]
    assert any(e["title"] == "撞车日程" for e in listing["events"])
    assert len(listing["conflicts"]) >= 1
    # 冲突双方都要被标记，前端才能描红
    flagged = [e for e in listing["events"] if e["has_conflict"]]
    assert len(flagged) >= 2


def test_schedule_task_creates_block_and_syncs_task(client):
    task = _mk_task(client, title="写周报", estimated_duration=45)
    start = TM + timedelta(hours=3)
    r = client.post(
        "/api/v1/calendar/schedule-task",
        json={"task_id": task["id"], "start": start.isoformat()},
    ).json()
    assert r["code"] == 0, r
    assert r["data"]["ok"] is True
    ev = r["data"]["event"]
    assert ev["task_id"] == task["id"]
    assert ev["source"] == "task"
    assert ev["duration_minutes"] == 45  # 用任务的预计耗时
    # 任务的计划时间被同步
    detail = client.get("/api/v1/tasks/" + task["id"]).json()["data"]
    assert detail["planned_start"] == start.isoformat(timespec="seconds")


def test_dragging_event_updates_task_planned_time(client):
    task = _mk_task(client, title="改期任务", estimated_duration=30)
    start = TM + timedelta(hours=5)
    r = client.post(
        "/api/v1/calendar/schedule-task",
        json={"task_id": task["id"], "start": start.isoformat()},
    ).json()
    event_id = r["data"]["event"]["id"]

    moved = start + timedelta(hours=1)
    r2 = client.put(
        "/api/v1/calendar/events/" + event_id,
        json={"start": moved.isoformat(), "end": (moved + timedelta(minutes=30)).isoformat()},
    ).json()
    assert r2["code"] == 0, r2
    detail = client.get("/api/v1/tasks/" + task["id"]).json()["data"]
    assert detail["planned_start"] == moved.isoformat(timespec="seconds")


def test_task_planned_time_change_syncs_event(client):
    task = _mk_task(client, title="反向同步", estimated_duration=30)
    start = TM + timedelta(hours=7)
    client.post("/api/v1/calendar/schedule-task", json={"task_id": task["id"], "start": start.isoformat()})

    new_start = start + timedelta(minutes=30)
    client.put(
        "/api/v1/tasks/" + task["id"],
        json={
            "planned_start": new_start.isoformat(),
            "planned_end": (new_start + timedelta(minutes=30)).isoformat(),
        },
    )
    events = client.get(
        "/api/v1/calendar/events",
        params={
            "start": datetime.combine(date.today(), time.min).isoformat(),
            "end": (datetime.combine(date.today(), time.min) + timedelta(days=5)).isoformat(),
        },
    ).json()["data"]["events"]
    mine = [e for e in events if e["task_id"] == task["id"]]
    assert len(mine) == 1
    assert mine[0]["start"] == new_start.isoformat(timespec="seconds")


def test_unschedule_clears_both_sides(client):
    task = _mk_task(client, title="撤下任务", estimated_duration=30)
    start = TM + timedelta(hours=9)
    client.post("/api/v1/calendar/schedule-task", json={"task_id": task["id"], "start": start.isoformat()})
    r = client.post("/api/v1/calendar/unschedule-task", json={"task_id": task["id"]}).json()
    assert r["code"] == 0
    assert r["data"]["removed"] == 1
    detail = client.get("/api/v1/tasks/" + task["id"]).json()["data"]
    assert detail["planned_start"] is None


def test_schedule_with_auto_place_finds_free_slot(client):
    task = _mk_task(client, title="自动找空档", estimated_duration=30)
    r = client.post(
        "/api/v1/calendar/schedule-task",
        json={"task_id": task["id"], "auto_date": (date.today() + timedelta(days=3)).isoformat()},
    ).json()
    assert r["code"] == 0, r
    assert r["data"]["ok"] is True
    assert r["data"]["event"]["start"]


def test_template_is_idempotent(client):
    day = date.today() + timedelta(days=7)
    r = client.post("/api/v1/calendar/template", json={"start_date": day.isoformat()}).json()
    assert r["code"] == 0, r
    created_first = r["data"]["created"]
    assert created_first > 0

    r2 = client.post("/api/v1/calendar/template", json={"start_date": day.isoformat()}).json()
    assert r2["data"]["created"] == 0
    assert r2["data"]["skipped"] == created_first

    listing = client.get("/api/v1/calendar/day", params={"date": day.isoformat()}).json()["data"]
    assert all(e["is_fixed"] for e in listing["events"])
    assert listing["load"]["planned_minutes"] == 0  # 固定块不算计划负荷

    cleared = client.post("/api/v1/calendar/template/clear", json={"start_date": day.isoformat()}).json()
    assert cleared["data"]["removed"] == created_first


def test_load_ratio_and_overload(client):
    day = date.today() + timedelta(days=10)
    listing = client.get("/api/v1/calendar/day", params={"date": day.isoformat()}).json()["data"]
    assert listing["load"]["capacity_minutes"] > 0
    assert listing["load"]["ratio"] == 0

    # 往工作日可安排时段里塞满 90% 的时长，应触发过载
    windows = listing["load"]["windows"]
    total = sum(w["minutes"] for w in windows)
    target = int(total * 0.9)
    start = datetime.fromisoformat(windows[0]["start"])
    r = _mk_event(
        client,
        start,
        start + timedelta(minutes=min(target, 600)),
        title="大块占用",
        event_type="work",
        is_fixed=False,
    )
    assert r["code"] == 0, r
    after = client.get("/api/v1/calendar/day", params={"date": day.isoformat()}).json()["data"]
    assert after["load"]["ratio"] >= 60
    assert after["load"]["planned_minutes"] > 0


def test_month_view_groups_days(client):
    today = date.today()
    got = client.get("/api/v1/calendar/month", params={"year": today.year, "month": today.month}).json()
    assert got["code"] == 0
    days = got["data"]["days"]
    assert len(days) >= 28
    assert days[0]["date"].endswith("-01")


def test_delete_event_needs_confirm(client):
    r = _mk_event(client, TM + timedelta(hours=11), TM + timedelta(hours=12))
    event_id = r["data"]["id"]
    bad = client.delete("/api/v1/calendar/events/" + event_id).json()
    assert bad["code"] == 40000
    ok = client.delete("/api/v1/calendar/events/" + event_id, params={"confirm": "true"}).json()
    assert ok["code"] == 0
    gone = client.delete("/api/v1/calendar/events/" + event_id, params={"confirm": "true"}).json()
    assert gone["code"] == 40000


def test_dashboard_has_calendar_block(client):
    data = client.get("/api/v1/dashboard/summary").json()["data"]
    assert "calendar" in data
    assert isinstance(data["calendar"]["events"], list)
    assert data["calendar"]["load"]["capacity_minutes"] >= 0
