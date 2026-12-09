# -*- coding: utf-8 -*-
"""命令行备份（供 backup.bat 调用，服务运行时也可用）。"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "backend"))

from app.services.backup_service import create_backup  # noqa: E402


def main():
    try:
        info = create_backup(reason="cli")
        print("备份完成:", info["id"])
        print("大小:", round(info["size_bytes"] / 1024, 1), "KB")
        print("位置: D:\\WorkLifeOS\\data\\backups\\" + info["id"])
        return 0
    except Exception as exc:
        print("备份失败:", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
