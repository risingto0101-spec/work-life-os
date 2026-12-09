# -*- coding: utf-8 -*-
"""运行环境自检：把结果写到 scripts\\env-check-result.txt，然后用记事本打开。

之所以用 Python 而不是批处理来做：
批处理里的中文依赖控制台代码页（936/65001），文件一旦被别的工具存成 UTF-8
就会整段乱码、甚至把命令拆断，报一堆「不是内部或外部命令」。
这里把中文放在 .py 里（源码 UTF-8，输出文件也 UTF-8），批处理只负责调用，
永远不会碰中文字节。
"""
from __future__ import annotations

import os
import platform
import re
import socket
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "scripts", "env-check-result.txt")
LINE = "=" * 52


def app_version():
    try:
        with open(os.path.join(BASE, "backend", "app", "main.py"), encoding="utf-8") as f:
            src = f.read()
        v = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', src)
        p = re.search(r'PHASE\s*=\s*"([^"]+)"', src)
        return "%s  %s" % (v.group(1) if v else "?", p.group(1) if p else "?")
    except Exception as exc:
        return "读取失败: %s" % exc


def config_port():
    import json

    path = os.path.join(BASE, "data", "config.json")
    if not os.path.exists(path):
        return 8800
    try:
        with open(path, encoding="utf-8") as f:
            return int(json.load(f).get("port", 8800))
    except Exception:
        return 8800


def port_state(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return "空闲，可以启动"
        except OSError:
            return "已被占用（可能服务已在运行）"


def browsers():
    found = []
    roots = [
        ("Edge", os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)") + r"\Microsoft\Edge\Application"),
        ("Edge", os.environ.get("ProgramFiles", r"C:\Program Files") + r"\Microsoft\Edge\Application"),
        ("Chrome", os.environ.get("ProgramFiles", r"C:\Program Files") + r"\Google\Chrome\Application"),
        ("Chrome", os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)") + r"\Google\Chrome\Application"),
    ]
    seen = set()
    for name, root in roots:
        if not os.path.isdir(root) or name in seen:
            continue
        versions = [d for d in os.listdir(root) if re.match(r"^\d+\.", d)]
        if versions:
            seen.add(name)
            found.append("%s %s" % (name, sorted(versions)[-1]))
    return found or ["未找到 Edge / Chrome（系统自带 IE 无法运行本程序）"]


def deps():
    out = []
    for mod in ("fastapi", "uvicorn", "sqlalchemy", "pydantic"):
        try:
            m = __import__(mod)
            out.append("%s %s" % (mod, getattr(m, "__version__", "?")))
        except Exception:
            out.append("%s 未安装" % mod)
    return out


DLLS = (
    "ucrtbase.dll",
    "msvcp140.dll",
    "vcruntime140.dll",
    "api-ms-win-crt-runtime-l1-1-0.dll",
    "api-ms-win-core-path-l1-1-0.dll",
)


def dll_state():
    root = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    out = []
    for name in DLLS:
        out.append(("[OK]   " if os.path.exists(os.path.join(root, name)) else "[缺失] ") + name)
    return out


def data_state():
    db = os.path.join(BASE, "data", "worklifeos.db")
    if not os.path.exists(db):
        return ["数据库尚未创建（首次启动会自动生成）"]
    size = os.path.getsize(db) / 1024.0 / 1024.0
    files = ["worklifeos.db  %.2f MB" % size]
    for wal in ("worklifeos.db-wal", "worklifeos.db-shm"):
        p = os.path.join(BASE, "data", wal)
        if os.path.exists(p):
            files.append("%s  %.2f MB" % (wal, os.path.getsize(p) / 1024.0 / 1024.0))
    backups = os.path.join(BASE, "data", "backups")
    if os.path.isdir(backups):
        files.append("备份文件数量: %d" % len([f for f in os.listdir(backups) if f.endswith(".zip")]))
    return files


def collect():
    port = config_port()
    rows = []
    add = rows.append
    add(LINE)
    add("  Work-Life OS  运行环境自检")
    add("  计算机: %s    账号: %s" % (platform.node(), os.environ.get("USERNAME", "?")))
    add("  目录  : %s" % BASE)
    add(LINE)
    add("")
    add("[1] 程序版本")
    add("    " + app_version())
    add("")
    add("[2] 系统")
    add("    %s" % platform.platform())
    add("    Python %s (%s)" % (platform.python_version(), platform.machine()))
    add("    便携运行时: %s" % ("存在" if os.path.exists(os.path.join(BASE, "runtime", "python", "python.exe")) else "缺失"))
    add("")
    add("[3] 系统依赖 DLL")
    for d in dll_state():
        add("    " + d)
    add("")
    add("[4] 依赖")
    for d in deps():
        add("    " + d)
    add("")
    add("[5] 端口")
    add("    %d  %s" % (port, port_state(port)))
    add("")
    add("[6] 数据")
    for d in data_state():
        add("    " + d)
    add("")
    add("[7] 浏览器")
    for b in browsers():
        add("    " + b)
    add("")
    add("[8] 提示")
    add("    - 必须使用 Edge / Chrome 80 以上，IE 无法运行本程序")
    add("    - 出现 api-ms-win-core-path 缺失报错说明系统不是 Win7 SP1，需先装 SP1")
    add("    - 端口被占用时程序会自动顺延到下一个端口，看启动窗口提示的地址")
    add(LINE)
    return "\n".join(rows) + "\n"


def main():
    text = collect()
    try:
        sys.stdout.write(text)
    except Exception:
        pass
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        subprocess.Popen(["notepad.exe", OUT])
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
