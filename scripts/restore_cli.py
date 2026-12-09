# -*- coding: utf-8 -*-
"""命令行恢复（供 restore.bat 调用）。恢复前会自动再做一次当前数据备份。"""
import os
import shutil
import sys
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
BACKUPS = os.path.join(DATA, "backups")
DB = os.path.join(DATA, "worklifeos.db")


def list_backups():
    if not os.path.isdir(BACKUPS):
        return []
    names = [d for d in os.listdir(BACKUPS) if os.path.isdir(os.path.join(BACKUPS, d))]
    return sorted(names, reverse=True)


def main():
    items = list_backups()
    if not items:
        print("没有可用的备份。请先执行一次备份。")
        return 1

    print("可用备份（最新在上）：")
    for idx, name in enumerate(items, 1):
        db = os.path.join(BACKUPS, name, "worklifeos.db")
        size = round(os.path.getsize(db) / 1024, 1) if os.path.exists(db) else 0
        print("  %2d) %s  (%s KB)" % (idx, name, size))

    print("")
    raw = input("请输入要恢复的序号（直接回车取消）: ").strip()
    if not raw:
        print("已取消。")
        return 0
    if not raw.isdigit() or not (1 <= int(raw) <= len(items)):
        print("序号无效。")
        return 1

    chosen = items[int(raw) - 1]
    print("即将用 [%s] 覆盖当前数据。" % chosen)
    confirm = input("确认请输入 YES: ").strip()
    if confirm != "YES":
        print("已取消。")
        return 0

    if not os.path.exists(DB):
        print("当前没有数据库文件，直接恢复。")
    else:
        safety = "before-restore_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        target = os.path.join(BACKUPS, safety)
        os.makedirs(target, exist_ok=True)
        shutil.copy2(DB, os.path.join(target, "worklifeos.db"))
        print("已保存当前数据副本:", safety)

    shutil.copy2(os.path.join(BACKUPS, chosen, "worklifeos.db"), DB)
    for extra in (DB + "-wal", DB + "-shm"):
        if os.path.exists(extra):
            os.remove(extra)
    print("恢复完成。请重新启动 Work-Life OS。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
