# -*- coding: utf-8 -*-
"""备份、恢复与全量导出。"""
from __future__ import annotations

import json
import shutil
from datetime import datetime

from sqlalchemy import inspect, text

from ..config import settings
from ..database import SessionLocal, engine
from ..models import Base
from .settings_service import load_secrets, get_all_settings

MAX_BACKUPS = 30


def _db_file():
    return settings.db_path


def create_backup(reason="manual"):
    """把数据库与配置复制到 data/backups/backup_时间戳/，并清理超出保留数的旧备份。"""
    db_file = _db_file()
    if not db_file or not db_file.exists():
        raise FileNotFoundError("数据库文件不存在")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = settings.backup_dir / ("backup_" + stamp)
    suffix = 1
    while target.exists():
        suffix += 1
        target = settings.backup_dir / ("backup_" + stamp + "_" + str(suffix))
    target.mkdir(parents=True, exist_ok=True)

    # WAL 模式下先做 checkpoint，保证 .db 文件包含全部已提交数据
    try:
        with engine.connect() as conn:
            conn.execute(text("PRAGMA wal_checkpoint(FULL)"))
    except Exception:
        pass

    shutil.copy2(str(db_file), str(target / "worklifeos.db"))
    config_file = settings.data_dir / "config.json"
    if config_file.exists():
        shutil.copy2(str(config_file), str(target / "config.json"))
    secrets_file = settings.data_dir / "secrets.json"
    if secrets_file.exists():
        shutil.copy2(str(secrets_file), str(target / "secrets.json"))

    (target / "meta.json").write_text(
        json.dumps(
            {"created_at": datetime.now().isoformat(timespec="seconds"), "reason": reason},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    _prune()
    return {
        "id": target.name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "reason": reason,
        "size_bytes": (target / "worklifeos.db").stat().st_size,
    }


def _prune():
    items = sorted([p for p in settings.backup_dir.iterdir() if p.is_dir()])
    for old in items[:-MAX_BACKUPS]:
        shutil.rmtree(str(old), ignore_errors=True)


def list_backups():
    items = []
    for path in sorted(settings.backup_dir.iterdir(), reverse=True):
        if not path.is_dir():
            continue
        meta = {}
        meta_file = path / "meta.json"
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        db_file = path / "worklifeos.db"
        items.append(
            {
                "id": path.name,
                "created_at": meta.get("created_at"),
                "reason": meta.get("reason"),
                "size_bytes": db_file.stat().st_size if db_file.exists() else 0,
            }
        )
    return items


def _jsonable(value):
    from datetime import date as _date

    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, _date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", "replace")
    return value


def export_all():
    """全量导出为可读 JSON（不含 API Key）。"""
    db = SessionLocal()
    try:
        payload = {"exported_at": datetime.now().isoformat(timespec="seconds"), "tables": {}}
        inspector = inspect(engine)
        for table_name in inspector.get_table_names():
            if table_name == "alembic_version":
                continue
            rows = db.execute(text("SELECT * FROM " + table_name)).mappings().all()
            payload["tables"][table_name] = [
                {k: _jsonable(v) for k, v in dict(r).items()} for r in rows
            ]
        payload["settings"] = get_all_settings(db)
        return payload
    finally:
        db.close()


def restore_backup(backup_id):
    """恢复备份。恢复前先把当前状态再备份一次，避免误操作丢失。"""
    source = settings.backup_dir / backup_id
    if not source.is_dir():
        raise FileNotFoundError("备份不存在: " + backup_id)
    db_file = _db_file()
    if not db_file:
        raise ValueError("当前使用非 SQLite 数据库，不支持文件恢复")

    safety = create_backup(reason="before-restore")
    # Windows 下覆盖被占用的文件会失败：先释放连接池
    engine.dispose()
    shutil.copy2(str(source / "worklifeos.db"), str(db_file))
    # 清理可能残留的 WAL/SHM，否则会读到旧日志
    for extra in (".db-wal", ".db-shm"):
        p = db_file.parent / (db_file.name + extra)
        if p.exists():
            p.unlink()
    return {"restored_from": backup_id, "safety_backup": safety["id"]}
