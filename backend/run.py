# -*- coding: utf-8 -*-
"""Work-Life OS 启动入口。

- 修正 sys.path（便携版 Python 的 _pth 不会把当前目录加入搜索路径）
- 端口被占用时自动顺延
- 启动后自动打开浏览器
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

BANNER = r"""
  _      _  __        ___  ____
 | |    (_)/ _| ___  / _ \/ ___|
 | |    | | |_ / _ \| | | \___ \
 | |___ | |  _|  __/| |_| |___) |
 |_____||_|_|  \___| \___/|____/
"""


def _is_free(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def main():
    from app.config import settings

    port = settings.port
    if not _is_free(settings.host, port):
        for candidate in range(port + 1, port + 6):
            if _is_free(settings.host, candidate):
                print("[提示] 端口 %s 已被占用，改用 %s" % (port, candidate))
                port = candidate
                break
        else:
            print("[错误] %s 起 6 个端口都被占用，请修改 data/config.json 中的 port" % port)
            return 1

    url = "http://%s:%s" % (settings.host, port)
    from app.main import APP_VERSION, PHASE

    print(BANNER)
    print("  Work-Life OS %s  \u00b7  %s" % (APP_VERSION, PHASE))
    print("  数据目录 : %s" % settings.data_dir)
    print("  数据库   : %s" % settings.database_url)
    print("  访问地址 : %s" % url)
    print("  关闭此窗口即停止服务（数据已实时保存）")
    print("-" * 58)

    if os.environ.get("WLO_NO_BROWSER") != "1":
        threading.Timer(1.8, lambda: webbrowser.open(url)).start()

    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=port, log_level="info", access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
