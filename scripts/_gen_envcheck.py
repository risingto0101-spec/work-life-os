# -*- coding: utf-8 -*-
"""生成 GBK 编码的环境自检批处理（Win7 cmd 默认代码页 936）"""
bat = r'''@echo off
chcp 936 >nul 2>&1
setlocal enabledelayedexpansion
set "OUT=%~dp0env-check-result.txt"
set "PFX=%ProgramFiles(x86)%"
set "PF=%ProgramFiles%"

> "%OUT%" echo ============================================
>>"%OUT%" echo   Work-Life OS 运行环境自检
>>"%OUT%" echo   计算机: %COMPUTERNAME%   账号域: %USERDOMAIN%\%USERNAME%
>>"%OUT%" echo ============================================
>>"%OUT%" echo.

>>"%OUT%" echo [1] 系统版本
ver >>"%OUT%" 2>&1
>>"%OUT%" echo.

>>"%OUT%" echo [2] 浏览器版本（Work-Life OS 需要 Chrome/Edge 80 或以上）
if exist "%PFX%\Microsoft\Edge\Application" (
  >>"%OUT%" echo   Edge 已安装，版本目录:
  dir /b /ad "%PFX%\Microsoft\Edge\Application" 2>nul | findstr /r "^[0-9]" >>"%OUT%"
) else (
  >>"%OUT%" echo   Edge 未找到
)
if exist "%PF%\Google\Chrome\Application" (
  >>"%OUT%" echo   Chrome 已安装，版本目录:
  dir /b /ad "%PF%\Google\Chrome\Application" 2>nul | findstr /r "^[0-9]" >>"%OUT%"
) else (
  >>"%OUT%" echo   Chrome 未找到
)
>>"%OUT%" echo.

>>"%OUT%" echo [3] 关键 DLL 检查
for %%D in (ucrtbase.dll msvcp140.dll vcruntime140.dll api-ms-win-crt-runtime-l1-1-0.dll api-ms-win-core-path-l1-1-0.dll) do (
  if exist "%SystemRoot%\System32\%%D" (
    >>"%OUT%" echo   [OK]   %%D
  ) else (
    >>"%OUT%" echo   [缺失] %%D
  )
)
>>"%OUT%" echo.

>>"%OUT%" echo [4] 端口占用检查（Work-Life OS 默认 8800）
for %%P in (8800 8801 8080) do (
  netstat -ano | findstr /r /c:":%%P .*LISTENING" >nul 2>&1
  if errorlevel 1 (
    >>"%OUT%" echo   [空闲] 端口 %%P
  ) else (
    >>"%OUT%" echo   [占用] 端口 %%P
  )
)
>>"%OUT%" echo.

>>"%OUT%" echo [5] 内存
wmic OS get FreePhysicalMemory,TotalVisibleMemorySize /value 2>nul | findstr "=" >>"%OUT%"
>>"%OUT%" echo.

>>"%OUT%" echo [6] 权限与 Python
net session >nul 2>&1
if errorlevel 1 (
  >>"%OUT%" echo   管理员权限: 否
) else (
  >>"%OUT%" echo   管理员权限: 是
)
python --version >nul 2>&1
if errorlevel 1 (
  >>"%OUT%" echo   Python: 未安装（便携版自带运行时，无需安装）
) else (
  >>"%OUT%" echo   Python: 已安装
)
>>"%OUT%" echo.

>>"%OUT%" echo [7] 提示
>>"%OUT%" echo   · 第 2 项版本低于 80 时，需要升级浏览器
>>"%OUT%" echo   · api-ms-win-core-path 缺失是 Win7 正常现象，不影响 Python 3.8
>>"%OUT%" echo   · 8800 空闲即可正常运行
>>"%OUT%" echo ============================================

echo.
echo 自检完成，结果已保存到:
echo   %OUT%
echo.
start "" notepad "%OUT%"
endlocal
'''
with open(r'D:\WorkLifeOS\scripts\env_check.bat', 'w', encoding='gbk', newline='\r\n') as f:
    f.write(bat)
print('OK ->', r'D:\WorkLifeOS\scripts\env_check.bat')
