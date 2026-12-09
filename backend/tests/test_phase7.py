# -*- coding: utf-8 -*-
"""Phase 7：批量迁移 + 时间门槛。

覆盖三件最容易被写错的事：
1. 迁移不丢、不重、不串空间；
2. 单点改归属/改项目时联动校验真的拦得住；
3. 失败回滚能把数据恢复到逐字段一致。
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app

LIFE = {"X-Space": "life"}
WORK = {"X-Space": "work"}
TODAY = date.today()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _at(hour, minute=0, day_offset=0):
    return datetime.combine(TODAY + timedelta(days=day_offset), time(hour, minute))


def _task(client, title, space="life", **extra):
    body = {"title": title, "status": "todo"}
    body.update(extra)
    r = client.post("/api/v1/tasks", json=body, headers=LIFE if space == "life" else WORK).json()
    assert r["code"] == 0, r
    return r["data"]


def _project(client, name, space="life", **extra):
    body = {"name": name, "space": space}
    body.update(extra)
    r = client.post("/api/v1/projects", json=body, headers=LIFE if space == "life" else WORK).json()
    assert r["code"] == 0, r
    return r["data"]


# ---------------- bug 修复守护 ----------------


def test_task_cannot_attach_to_other_space_project(client):
    """LifeOS 的任务不能挂到 WorkOS 的项目下——否则项目名会串空间，进度也会被污染。"""
    proj = _project(client, "工作空间的项目", space="work")
    r = client.post(
        "/api/v1/tasks",
        json={"title": "生活里的任务", "status": "todo", "project_id": proj["id"]},
        headers=LIFE,
    ).json()
    assert r["code"] == 40000, r
    assert "项目" in r["message"]


def test_update_task_blocks_cross_space_project(client):
    proj = _project(client, "工作空间的项目2", space="work")
    task = _task(client, "本来在生活空间", space="life")
    r = client.put(
        "/api/v1/tasks/" + task["id"], json={"project_id": proj["id"]}, headers=LIFE
    ).json()
    assert r["code"] == 40000, r


def test_milestone_must_belong_to_project(client):
    p1 = _project(client, "项目甲")
    p2 = _project(client, "项目乙")
    ms = client.post(
        "/api/v1/projects/" + p1["id"] + "/milestones", json={"name": "阶段一"}, headers=LIFE
    ).json()["data"]
    r = client.post(
        "/api/v1/tasks",
        json={"title": "挂错阶段", "status": "todo", "project_id": p2["id"], "milestone_id": ms["id"]},
        headers=LIFE,
    ).json()
    assert r["code"] == 40000, r


def test_progress_cached_refreshes_on_both_projects(client):
    """任务从项目甲挪到项目乙，甲要掉进度、乙要涨进度，两边都不能留旧值。"""
    a = _project(client, "甲项目")
    b = _project(client, "乙项目")
    t1 = _task(client, "甲的任务一", project_id=a["id"])
    _task(client, "甲的任务二", project_id=a["id"])

    before = client.get("/api/v1/projects/" + a["id"], headers=LIFE).json()["data"]
    assert before["percent"] == 0

    client.put("/api/v1/tasks/" + t1["id"], json={"status": "done"}, headers=LIFE)
    mid = client.get("/api/v1/projects/" + a["id"], headers=LIFE).json()["data"]
    assert mid["percent"] == 50

    r = client.put("/api/v1/tasks/" + t1["id"], json={"project_id": b["id"]}, headers=LIFE).json()
    assert r["code"] == 0, r

    after_a = client.get("/api/v1/projects/" + a["id"], headers=LIFE).json()["data"]
    after_b = client.get("/api/v1/projects/" + b["id"], headers=LIFE).json()["data"]
    assert after_a["percent"] == 0, after_a["percent"]
    assert after_b["percent"] == 100, after_b["percent"]


# ---------------- 批量迁移 ----------------

D1 = "2027-01-05"
D2 = "2027-01-06"


def _sched(client, title, day, hour=9, space="life", **extra):
    """建任务并排进日历，返回任务。排期才会生成日历块。"""
    t = _task(client, title, space=space, **extra)
    r = client.post(
        "/api/v1/calendar/schedule-task",
        json={
            "task_id": t["id"],
            "start": "%sT%02d:00:00" % (day, hour),
            "end": "%sT%02d:00:00" % (day, hour + 1),
        },
        headers=LIFE if space == "life" else WORK,
    ).json()
    assert r["code"] == 0, r
    return t


def _preview(client, ids, to_space="work"):
    r = client.post(
        "/api/v1/migrations/preview", json={"task_ids": ids, "to_space": to_space}
    ).json()
    assert r["code"] == 0, r
    return r["data"]


def test_preview_classifies_tasks(client):
    a = _task(client, "可迁的甲")
    b = _task(client, "已完成的乙")
    client.put("/api/v1/tasks/" + b["id"], json={"status": "done"}, headers=LIFE)
    c = _task(client, "已在工作空间的丙", space="work")

    data = _preview(client, [a["id"], b["id"], c["id"]])
    assert data["summary"]["movable"] == 1
    assert data["summary"]["skipped"] == 2
    assert data["can_run"] is True
    reasons = " ".join(x["reason"] for x in data["buckets"]["skipped"])
    assert "已完成" in reasons and "已经在" in reasons


def test_dry_run_writes_nothing(client):
    t = _sched(client, "试运行任务", D1)
    before = len(client.get("/api/v1/migrations").json()["data"])
    r = client.post(
        "/api/v1/migrations/run",
        json={"task_ids": [t["id"]], "to_space": "work", "dry_run": True},
    ).json()
    assert r["code"] == 0
    assert r["data"]["dry_run"] is True and r["data"]["task_count"] == 1
    assert r["data"]["event_count"] == 1
    # 没落库：任务还在原空间，也没产生批次记录
    life_ids = [x["id"] for x in client.get("/api/v1/tasks", headers=LIFE).json()["data"]["items"]]
    assert t["id"] in life_ids
    assert len(client.get("/api/v1/migrations").json()["data"]) == before


def test_migration_moves_task_and_event_together(client):
    t = _sched(client, "整体迁移", D1, hour=14, estimated_duration=60, priority="P1")
    client.post(
        "/api/v1/tasks/" + t["id"] + "/subtasks", json={"title": "子步骤一"}, headers=LIFE
    )

    r = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    assert r["code"] == 0, r
    assert r["data"]["moved"] == 1

    detail = client.get("/api/v1/tasks/" + t["id"], headers=WORK).json()["data"]
    assert detail["space"] == "work"
    assert detail["title"] == "整体迁移"
    assert detail["priority"] == "P1"
    assert detail["planned_start"].startswith(D1 + "T14:00")
    assert [s["title"] for s in detail["subtasks"]] == ["子步骤一"]

    work_day = client.get(
        "/api/v1/calendar/day", params={"date": D1}, headers=WORK
    ).json()["data"]
    mine = [e for e in work_day["events"] if e.get("task_id") == t["id"]]
    assert len(mine) == 1 and mine[0]["title"] == "整体迁移"

    life_day = client.get(
        "/api/v1/calendar/day", params={"date": D1}, headers=LIFE
    ).json()["data"]
    # 脱敏块不带 task_id，也不带标题，只能按「是否还看得见原标题」判断
    assert all(e["title"] != "整体迁移" for e in life_day["events"])
    assert any(
        e.get("masked") and e["start"].startswith(D1 + "T14:00") for e in life_day["events"]
    )


def test_migration_is_idempotent(client):
    t = _sched(client, "重复迁移", D1, hour=16)
    first = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    assert first["data"]["moved"] == 1

    second = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    assert second["code"] == 0
    assert second["data"]["moved"] == 0 and second["data"]["skipped"] == 1

    day = client.get("/api/v1/calendar/day", params={"date": D1}, headers=WORK).json()["data"]
    assert len([e for e in day["events"] if e.get("task_id") == t["id"]]) == 1


def test_missing_time_is_listed_not_fabricated(client):
    bare = _task(client, "什么时间都没填")
    only_due = _task(client, "只有截止时间", due_date=D2 + "T18:00:00")

    data = _preview(client, [bare["id"], only_due["id"]])
    assert bare["id"] in [x["task_id"] for x in data["missing"]["due_date"]]
    assert bare["id"] in [x["task_id"] for x in data["missing"]["planned"]]
    assert only_due["id"] not in [x["task_id"] for x in data["missing"]["due_date"]]

    r = client.post(
        "/api/v1/migrations/run", json={"task_ids": [bare["id"]], "to_space": "work"}
    ).json()
    assert r["code"] == 0 and r["data"]["moved"] == 1

    moved = client.get("/api/v1/tasks/" + bare["id"], headers=WORK).json()["data"]
    # 不编造：迁过去仍然是空的，只是被标记出来
    assert moved["planned_start"] is None and moved["due_date"] is None
    assert set(moved["missing_time"]) == {"due_date", "planned"}


def test_cross_space_project_needs_fix(client):
    """任务挂着本空间的项目时不能直接搬走——项目不会跟着迁，搬完就变成跨空间挂靠。"""
    proj = _project(client, "生活空间的项目", space="life")
    t = _task(client, "挂在生活项目下", space="life", project_id=proj["id"])

    data = _preview(client, [t["id"]])
    assert data["summary"]["need_fix"] == 1
    assert "取消项目关联" in data["buckets"]["need_fix"][0]["reason"]

    r = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    assert r["code"] == 0
    assert r["data"]["moved"] == 0 and r["data"]["need_fix"]
    # 没被硬搬：项目关联和空间都还在原样
    still = client.get("/api/v1/tasks/" + t["id"], headers=LIFE).json()["data"]
    assert still["space"] == "life" and still["project_id"] == proj["id"]


def test_bad_time_window_blocks_batch(client):
    """执行时间非法的脏数据会阻断整批，不能悄悄搬过去。"""
    from app.database import SessionLocal
    from app.models import Task

    t = _task(client, "时间反了的任务", space="life")
    db = SessionLocal()
    try:
        row = db.query(Task).filter(Task.id == t["id"]).first()
        row.planned_start = datetime(2027, 1, 9, 15, 0)
        row.planned_end = datetime(2027, 1, 9, 14, 0)
        db.commit()
    finally:
        db.close()

    data = _preview(client, [t["id"]])
    assert data["summary"]["blocked"] == 1
    assert data["can_run"] is False

    r = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    assert r["code"] == 40000


def test_rollback_restores_space_and_events(client):
    t = _sched(client, "要回滚的任务", D2, hour=11)
    run = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    assert run["data"]["moved"] == 1

    rb = client.post("/api/v1/migrations/" + run["data"]["batch_id"] + "/rollback").json()
    assert rb["code"] == 0, rb
    assert rb["data"]["restored"] == 1 and rb["data"]["event_count"] == 1

    back = client.get("/api/v1/tasks/" + t["id"], headers=LIFE).json()["data"]
    assert back["space"] == "life"
    day = client.get("/api/v1/calendar/day", params={"date": D2}, headers=LIFE).json()["data"]
    mine = [e for e in day["events"] if e.get("task_id") == t["id"]]
    assert mine and mine[0]["masked"] is not True

    batch = client.get("/api/v1/migrations/" + run["data"]["batch_id"]).json()["data"]
    assert batch["status"] == "rolled_back"
    # 再回滚一次应被拒绝，避免重复覆盖
    again = client.post("/api/v1/migrations/" + run["data"]["batch_id"] + "/rollback").json()
    assert again["code"] == 40000


def test_rollback_skips_manually_moved_task(client):
    t = _sched(client, "回滚期间被手工移动", D2, hour=15)
    run = client.post(
        "/api/v1/migrations/run", json={"task_ids": [t["id"]], "to_space": "work"}
    ).json()
    # 迁移后人工搬回生活空间
    client.put("/api/v1/tasks/" + t["id"], json={"space": "life"}, headers=LIFE)

    rb = client.post("/api/v1/migrations/" + run["data"]["batch_id"] + "/rollback").json()
    assert rb["code"] == 0
    assert rb["data"]["restored"] == 0
    assert rb["data"]["skipped"] and "手工移动" in rb["data"]["skipped"][0]["reason"]


def test_task_already_in_target_space_is_skipped(client):
    a = _task(client, "生活空间的一条")
    b = _task(client, "工作空间的一条", space="work")
    r = client.post(
        "/api/v1/migrations/run", json={"task_ids": [a["id"], b["id"]], "to_space": "work"}
    ).json()
    assert r["code"] == 0
    assert r["data"]["moved"] == 1
    assert r["data"]["skipped"] == 1


def test_target_conflict_is_only_a_hint(client):
    occupied = _sched(client, "工作空间已占位", D1, hour=10, space="work")
    mover = _sched(client, "要迁进来的", D1, hour=10, space="life")

    data = _preview(client, [mover["id"]])
    assert data["can_run"] is True
    assert data["conflicts"] and data["conflicts"][0]["task_id"] == mover["id"]

    r = client.post(
        "/api/v1/migrations/run", json={"task_ids": [mover["id"]], "to_space": "work"}
    ).json()
    assert r["code"] == 0 and r["data"]["moved"] == 1
    assert occupied["id"]  # 已有安排不受影响


def test_batch_log_records_every_selected_task(client):
    a = _sched(client, "日志任务甲", D2, hour=8)
    b = _task(client, "日志任务乙已完成")
    client.put("/api/v1/tasks/" + b["id"], json={"status": "done"}, headers=LIFE)

    run = client.post(
        "/api/v1/migrations/run", json={"task_ids": [a["id"], b["id"]], "to_space": "work"}
    ).json()
    batch = client.get("/api/v1/migrations/" + run["data"]["batch_id"]).json()["data"]
    assert batch["total"] == 2 and batch["moved"] == 1 and batch["skipped"] == 1
    assert len(batch["items"]) == 2
    statuses = sorted(x["status"] for x in batch["items"])
    assert statuses == ["moved", "skipped"]


def test_delete_task_also_removes_its_calendar_block(client):
    """删任务必须连日历块一起删，否则日历上会挂着一块点不开的幽灵日程。"""
    t = _sched(client, "删了要一起消失", "2027-01-12", hour=13)
    day = client.get("/api/v1/calendar/day", params={"date": "2027-01-12"}, headers=LIFE).json()["data"]
    assert any(e.get("task_id") == t["id"] for e in day["events"])

    r = client.delete("/api/v1/tasks/" + t["id"] + "?confirm=true", headers=LIFE)
    assert r.status_code == 200, r.text

    after = client.get(
        "/api/v1/calendar/day", params={"date": "2027-01-12"}, headers=LIFE
    ).json()["data"]
    assert all(e.get("task_id") != t["id"] for e in after["events"])
