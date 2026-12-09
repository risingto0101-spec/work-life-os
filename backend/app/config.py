# -*- coding: utf-8 -*-
"""Work-Life OS 全局配置。

配置优先级：环境变量 > data/config.json > 内置默认值。
所有路径/端口/数据库地址均可外部化，便于后续部署到云服务器。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# backend/app/config.py -> backend -> 项目根目录
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("WLO_DATA_DIR", ROOT_DIR / "data"))
CONFIG_FILE = DATA_DIR / "config.json"

DB_FILENAME = "worklifeos.db"

DEFAULT_CONFIG = {
    "host": "127.0.0.1",
    "port": 8800,
    "database_url": "",          # 空 = sqlite:///data/worklifeos.db
    "auth_enabled": False,       # 上云前置开关；本地模式默认关闭
    "timezone": "Asia/Shanghai",
    "app_name": "Work-Life OS",
}


def _load_file_config():
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


LEGACY_DB_FILENAME = "lifeos.db"


def migrate_legacy_db(data_dir: Path) -> bool:
    """老版本（LifeOS 时期）的库文件叫 lifeos.db。改名不丢数据：含 WAL/SHM 三个文件一起搬。

    只在「新文件不存在、旧文件存在」时动，重复启动不会反复搬。
    """
    new_db = data_dir / DB_FILENAME
    old_db = data_dir / LEGACY_DB_FILENAME
    if new_db.exists() or not old_db.exists():
        return False
    for suffix in ("", "-wal", "-shm"):
        src = data_dir / (LEGACY_DB_FILENAME + suffix)
        if src.exists():
            try:
                src.rename(data_dir / (DB_FILENAME + suffix))
            except OSError:
                return False
    return True


class Settings(object):
    def __init__(self):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update({k: v for k, v in _load_file_config().items() if v is not None})

        self.data_dir = DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        migrate_legacy_db(self.data_dir)

        self.host = os.environ.get("WLO_HOST", cfg["host"])
        self.port = int(os.environ.get("WLO_PORT", cfg["port"]))
        self.auth_enabled = str(
            os.environ.get("WLO_AUTH_ENABLED", cfg["auth_enabled"])
        ).lower() in ("1", "true", "yes", "on")
        self.timezone = cfg.get("timezone", "Asia/Shanghai")
        self.app_name = cfg.get("app_name", "Work-Life OS")
        if self.app_name == "Work-Life OS":  # 老配置文件里留着的旧名，自动纠正
            self.app_name = "Work-Life OS"

        db_url = os.environ.get("WLO_DATABASE_URL", cfg.get("database_url") or "")
        if not db_url:
            db_url = "sqlite:///" + str(self.data_dir / DB_FILENAME).replace("\\", "/")
        self.database_url = db_url

        self.web_dir = ROOT_DIR / "web"
        self.backup_dir = self.data_dir / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self):
        if self.database_url.startswith("sqlite:///"):
            return Path(self.database_url.replace("sqlite:///", ""))
        return None


settings = Settings()
