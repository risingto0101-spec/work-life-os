# -*- coding: utf-8 -*-
"""系统设置与默认初始值。

设置以 JSON 形式存在 app_settings 表（key/value），
API Key 单独存 data/secrets.json，永不通过接口返回到前端。
"""
from __future__ import annotations

import json
import uuid

from sqlalchemy.orm import Session

from ..config import settings as app_config
from ..models import AppSetting, Domain, User

SECRETS_FILE = app_config.data_dir / "secrets.json"

DEFAULT_RULES = [
    "加班较晚时不安排高强度个人学习。",
    "每天最多设置三件核心任务。",
    "每周保留不安排学习的自由时间。",
    "工作结束前预留约 10 分钟做收尾。",
    "休息时想到工作先记录到担忧箱，不在脑中反复处理。",
    "临时任务先进 Inbox，再判断是否改变日程。",
    "每周日安排 20–30 分钟复盘。",
]

DEFAULT_DOMAINS = [
    ("工作与职业发展", "#4b41b5"),
    ("英语学习", "#4d545f"),
    ("AI 技术学习", "#3e6152"),
    ("招聘自动化项目", "#4d545f"),
    ("家庭事务", "#9a7a3b"),
    ("伴侣关系", "#8b4239"),
    ("日常生活", "#507a67"),
    ("健康与休息", "#3e6152"),
    ("其他", "#5e6672"),
]

DEFAULT_SETTINGS = {
    "profile": {
        "name": "我",
        "timezone": "Asia/Shanghai",
    },
    "work": {
        "workdays": [0, 1, 2, 3, 4],
        "weekend": [5, 6],
        "overtime_until": "20:30",
    },
    "schedule": {
        "wake": "06:45",
        "leave_home": "07:30",
        "arrive_office": "08:30",
        "breakfast_end": "08:45",
        "lunch_start": "12:00",
        "lunch_end": "12:30",
        "work_end": "17:15",
        "home_arrive": "18:40",
        "dinner_end": "19:30",
        "free_start": "19:30",
        "free_end": "21:00",
        "wash_before": "23:00",
        "shutdown_minutes": 10,
    },
    "planning": {
        "max_core_tasks": 3,
        "load_ratio": 80,
        "buffer_minutes": 10,
        "allow_fill_weekend": False,
    },
    "rules": [],
    "ai": {
        "enabled": True,
        "provider_label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "temperature": 0.4,
        "timeout_seconds": 60,
        "send_scope": {
            "tasks": True,
            "calendar": True,
            "projects": True,
            "reviews": True,
            "rules": True,
        },
    },
    "system": {
        "schema_version": 1,
    },
}


def _default_rules():
    return [
        {
            "id": str(uuid.uuid4()),
            "text": text,
            "enabled": True,
            "builtin": True,
        }
        for text in DEFAULT_RULES
    ]


def get_setting(db, key, default=None):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if not row or row.value is None:
        return default
    try:
        return json.loads(row.value)
    except Exception:
        return default


def set_setting(db, key, value):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    payload = json.dumps(value, ensure_ascii=False)
    if row:
        row.value = payload
    else:
        db.add(AppSetting(key=key, value=payload))
    db.commit()


def get_all_settings(db):
    data = {}
    for section, values in DEFAULT_SETTINGS.items():
        stored = get_setting(db, section, None)
        if isinstance(values, dict) and isinstance(stored, dict):
            merged = dict(values)
            merged.update(stored)
            data[section] = merged
        elif stored is not None:
            data[section] = stored
        else:
            data[section] = values
    return data


def save_section(db, section, payload):
    current = get_setting(db, section, None)
    base = dict(DEFAULT_SETTINGS.get(section, {}))
    if isinstance(current, dict):
        base.update(current)
    base.update(payload)
    set_setting(db, section, base)
    return base


def load_secrets():
    if SECRETS_FILE.exists():
        try:
            return json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_secrets(data):
    SECRETS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def seed_defaults(db):
    """首次启动写入默认领域、规则与用户。可重复执行。"""
    if db.query(User).count() == 0:
        db.add(User(name="我", timezone=app_config.timezone))

    if db.query(Domain).count() == 0:
        for idx, (name, color) in enumerate(DEFAULT_DOMAINS):
            db.add(Domain(name=name, color=color, sort_order=idx))

    rules = get_setting(db, "rules", None)
    if not rules:
        set_setting(db, "rules", _default_rules())

    for section in ("profile", "work", "schedule", "planning", "ai", "system"):
        if get_setting(db, section, None) is None:
            set_setting(db, section, DEFAULT_SETTINGS[section])

    db.commit()
