# -*- coding: utf-8 -*-
"""批处理体检：.bat 必须「纯 ASCII + CRLF + 无 BOM」。

为什么要有这个检查：
Win7 的 cmd 按当前代码页（936）逐字节解析批处理。只要 .bat 里出现中文，
一旦文件被编辑器或同步工具改成 UTF-8，就会出现两种事故：
  1. 中文变乱码（难看但还能跑）；
  2. 双字节被拆断，命令行被切断，刷一屏「不是内部或外部命令」。
2026-12-02 就发生过第 2 种（start.bat 被存成 UTF-8 + LF，双击报错无法启动）。
所以规则是：.bat 里只写 ASCII，中文提示交给 Python 打印。

用法：
  python scripts/check_bats.py          # 只检查，有问题退出码 1
  python scripts/check_bats.py --fix    # 把换行统一成 CRLF，再检查
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"node_modules", "dist", "runtime", ".git", "web", "__pycache__"}


def bat_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.lower().endswith(".bat"):
                yield os.path.join(base, name)


def to_crlf(path):
    with open(path, "rb") as f:
        raw = f.read()
    fixed = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if fixed != raw:
        with open(path, "wb") as f:
            f.write(fixed)
        return True
    return False


def inspect(path):
    problems = []
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("有 UTF-8 BOM")
    if b"\r\n" not in raw and raw:
        problems.append("换行不是 CRLF")
    lf_only = raw.count(b"\n") - raw.count(b"\r\n")
    if lf_only:
        problems.append("%d 处 LF 换行" % lf_only)
    bad = [(i, b) for i, b in enumerate(raw) if b > 0x7F]
    if bad:
        line = raw[: bad[0][0]].count(b"\n") + 1
        problems.append("第 %d 行起有 %d 个非 ASCII 字节（中文请交给 Python 打印）" % (line, len(bad)))
    return problems


def main(argv):
    fix = "--fix" in argv
    bad = 0
    for path in sorted(bat_files()):
        rel = os.path.relpath(path, ROOT)
        if fix and to_crlf(path):
            print("FIXED  %s  换行已改为 CRLF" % rel)
        problems = inspect(path)
        if problems:
            bad += 1
            print("FAIL   %s  %s" % (rel, ";".join(problems)))
        else:
            print("OK     %s" % rel)
    print("-" * 52)
    print("检查 %d 个 .bat，%d 个有问题" % (len(list(bat_files())), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
