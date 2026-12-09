# -*- coding: utf-8 -*-
"""Phase 1 验收测试：建库、默认数据、设置持久化、领域/规则、备份与导出。"""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import SessionLocal
from app.services import settings_service as svc
from app.services.backup_service import create_backup, export_all, list_backups


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/api/v1/health").json()
    assert r["code"] == 0
    assert r["data"]["status"] == "ok"
    assert r["data"]["python"].startswith("3.")


def test_seed_domains_and_rules(client):
    domains = client.get("/api/v1/domains").json()["data"]
    assert len(domains) == 9
    assert domains[0]["name"] == "工作与职业发展"

    rules = client.get("/api/v1/rules").json()["data"]
    assert len(rules) == 7
    assert all(r["enabled"] for r in rules)


def test_settings_persist_between_sessions(client):
    r = client.put("/api/v1/settings/schedule", json={"wake": "06:30"}).json()
    assert r["code"] == 0
    assert r["data"]["wake"] == "06:30"

    # 新会话重新读取，确认落库而非仅内存
    db = SessionLocal()
    try:
        assert svc.get_setting(db, "schedule")["wake"] == "06:30"
    finally:
        db.close()

    again = client.get("/api/v1/settings").json()["data"]
    assert again["schedule"]["wake"] == "06:30"


def test_unknown_section_rejected(client):
    r = client.put("/api/v1/settings/not_exist", json={"a": 1}).json()
    assert r["code"] == 40000


def test_api_key_never_returned(client):
    r = client.post("/api/v1/settings/ai/key", json={"api_key": "sk-test-123456"})
    assert r.json()["code"] == 0

    data = client.get("/api/v1/settings").json()["data"]
    blob = json.dumps(data, ensure_ascii=False)
    assert "sk-test-123456" not in blob
    assert data["ai"]["has_key"] is True
    assert data["ai"]["key_hint"].endswith("3456")

    client.delete("/api/v1/settings/ai/key")
    assert client.get("/api/v1/settings").json()["data"]["ai"]["has_key"] is False


def test_domain_crud(client):
    created = client.post("/api/v1/domains", json={"name": "测试领域", "color": "#123456"}).json()
    assert created["code"] == 0
    new_id = created["data"]["id"]

    # 重名拒绝
    dup = client.post("/api/v1/domains", json={"name": "测试领域"}).json()
    assert dup["code"] == 40000

    renamed = client.put("/api/v1/domains/" + new_id, json={"name": "测试领域2"}).json()
    assert renamed["code"] == 0

    # 未确认不允许删除
    assert client.delete("/api/v1/domains/" + new_id).json()["code"] == 40000
    assert client.delete("/api/v1/domains/" + new_id + "?confirm=true").json()["code"] == 0

    remain = [d for d in client.get("/api/v1/domains").json()["data"] if d["id"] == new_id]
    assert remain == []


def test_rules_crud(client):
    added = client.post("/api/v1/rules", json={"text": "晚上不处理工作消息"}).json()
    assert added["code"] == 0
    rule_id = added["data"][-1]["id"]

    off = client.put("/api/v1/rules/" + rule_id, json={"enabled": False}).json()
    assert off["code"] == 0
    assert [r for r in off["data"] if r["id"] == rule_id][0]["enabled"] is False

    left = client.delete("/api/v1/rules/" + rule_id).json()
    assert left["code"] == 0
    assert all(r["id"] != rule_id for r in left["data"])


def test_backup_creates_snapshot(client):
    info = create_backup(reason="test")
    assert info["id"].startswith("backup_")
    assert info["size_bytes"] > 0

    items = list_backups()
    assert items[0]["id"] == info["id"]

    r = client.post("/api/v1/backup/create").json()
    assert r["code"] == 0


def test_export_is_serializable():
    payload = export_all()
    text = json.dumps(payload, ensure_ascii=False)
    assert "domains" in payload["tables"]
    assert "tasks" in payload["tables"]
    assert "settings" in payload
    assert len(text) > 100


def test_dashboard_summary(client):
    r = client.get("/api/v1/dashboard/summary").json()
    assert r["code"] == 0
    data = r["data"]
    assert data["counts"]["domains"] >= 9
    assert "weekday" in data
    assert data["schedule"]["wake"] == "06:30"


def test_restore_backup_and_data_comes_back(client):
    from app.services.backup_service import restore_backup

    client.put("/api/v1/settings/schedule", json={"wake": "05:55"})
    backup_id = create_backup(reason="pre-restore-test")["id"]

    client.put("/api/v1/settings/schedule", json={"wake": "09:99"})
    assert client.get("/api/v1/settings").json()["data"]["schedule"]["wake"] == "09:99"

    result = restore_backup(backup_id)
    assert result["restored_from"] == backup_id
    assert result["safety_backup"] in [b["id"] for b in list_backups()]

    db = SessionLocal()
    try:
        assert svc.get_setting(db, "schedule")["wake"] == "05:55"
    finally:
        db.close()
