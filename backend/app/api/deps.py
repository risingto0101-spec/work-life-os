# -*- coding: utf-8 -*-
"""公共依赖：从请求头取当前空间。

前端在 api 层统一带上 `X-Space: life|work`，后端默认 life。
放在依赖里而不是每个接口一个 query 参数，是为了避免「某个接口忘了带空间」而漏数据。
"""
from __future__ import annotations

from typing import Optional

from fastapi import Header

from ..spaces import DEFAULT_SPACE, normalize_space


def current_space(x_space: Optional[str] = Header(default=None, alias="X-Space")) -> str:
    return normalize_space(x_space, DEFAULT_SPACE)
