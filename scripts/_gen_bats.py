# -*- coding: utf-8 -*-
"""生成 GBK 编码的 .bat（Win7 cmd 默认代码页 936，UTF-8 会乱码）。"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NL = "\r\n"

START = r'''@echo off
chcp 936 >nul 2>&1
title Work-Life OS - 个人生活与工作管理
cd /d "%~dp0"

if not exist "runtime\python\python.exe" (
  echo.
  echo [错误] 找不到 runtime\python\python.exe
  echo 说明：请确认压缩包已完整解压，不要只复制部分文件。
  echo.
  pause
  exit /b 1
)

if not exist "web\index.html" (
  echo [警告] 未找到前端文件请先构建，界面可能无法显示。
  echo.
)

echo.
echo ============================================
echo   Work-Life OS 正在启动，请勿关闭此窗口
echo   浏览器会自动打开 http://127.0.0.1:8800
echo   使用完毕后，关闭此窗口即停止服务
echo ============================================
echo.

"runtime\python\python.exe" "backend\run.py"

echo.
echo [服务已停止]
pause
'''

BACKUP = r'''@echo off
chcp 936 >nul 2>&1
title Work-Life OS - 备份数据
cd /d "%~dp0"

if not exist "runtime\python\python.exe" (
  echo [错误] 找不到 runtime\python\python.exe
  pause
  exit /b 1
)

echo.
echo 正在备份数据（服务运行时也可以执行）...
echo.
"runtime\python\python.exe" "scripts\backup_cli.py"
echo.
pause
'''

RESTORE = r'''@echo off
chcp 936 >nul 2>&1
title Work-Life OS - 恢复数据
cd /d "%~dp0"

if not exist "runtime\python\python.exe" (
  echo [错误] 找不到 runtime\python\python.exe
  pause
  exit /b 1
)

echo.
echo 建议先关闭 Work-Life OS 服务（关闭启动窗口）再恢复。
echo.
"runtime\python\python.exe" "scripts\restore_cli.py"
echo.
pause
'''

FILES = {
    "start.bat": START,
    "backup.bat": BACKUP,
    "restore.bat": RESTORE,
}

for name, content in FILES.items():
    path = os.path.join(ROOT, name)
    with open(path, "w", encoding="gbk", newline=NL) as f:
        f.write(content.replace("\n", NL))
    print("written", path)
