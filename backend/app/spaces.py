# -*- coding: utf-8 -*-
"""空间（LifeOS / WorkOS）定义。

Work-Life OS 是产品名，下面有两个可切换的空间：
- LifeOS：个人生活
- WorkOS：工作

两者数据和日程严格隔离：本空间能看到自己的日程详情，
另一个空间在同一时段的安排只会显示为「该时间段已被占用」，不带任何标题、类型、领域。
"""
from __future__ import annotations

from typing import Optional

LIFE = "life"
WORK = "work"

SPACES = {LIFE: "LifeOS", WORK: "WorkOS"}
DEFAULT_SPACE = LIFE


def normalize_space(value: Optional[str], fallback: str = DEFAULT_SPACE) -> str:
    """非法值一律落回默认空间，避免脏数据把隔离打出缺口。"""
    if not value:
        return fallback
    text = str(value).strip().lower()
    return text if text in SPACES else fallback


def space_label(value: Optional[str]) -> str:
    return SPACES.get(normalize_space(value), SPACES[DEFAULT_SPACE])


def other_space(value: Optional[str]) -> str:
    return WORK if normalize_space(value) == LIFE else LIFE
