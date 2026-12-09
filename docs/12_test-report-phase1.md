# 测试报告 · Phase 1（v0.1.0）

> 测试环境：Windows 10 22H2 / Python 3.8.10（便携运行时）/ Edge 130 无头浏览器
> 测试时间：2026-11-30

## 1. 自动化测试（pytest）

命令：`runtime\python\python.exe -m pytest backend\tests -q`
结果：**11 passed, 0 failed**（耗时 2.7s）

| # | 用例 | 验证内容 | 结果 |
|---|------|----------|------|
| 1 | test_health | 健康检查返回版本、Python 版本、AI 配置状态 | ✅ |
| 2 | test_seed_domains_and_rules | 首次启动写入 9 个领域、7 条规则 | ✅ |
| 3 | test_settings_persist_between_sessions | 修改作息后新会话仍读到新值（真实落库） | ✅ |
| 4 | test_unknown_section_rejected | 非法设置分组被拒绝（错误码 40000） | ✅ |
| 5 | test_api_key_never_returned | API Key 不出现在任何接口响应中，仅返回掩码 | ✅ |
| 6 | test_domain_crud | 领域新增/改色/改名/重名拒绝/软删除/确认机制 | ✅ |
| 7 | test_rules_crud | 规则新增、启停、删除 | ✅ |
| 8 | test_backup_creates_snapshot | 备份生成、列表、大小非零 | ✅ |
| 9 | test_export_is_serializable | 全量导出 JSON 可序列化（含日期时间） | ✅ |
| 10 | test_dashboard_summary | 首页聚合数据正确 | ✅ |
| 11 | test_restore_backup_and_data_comes_back | 改数据 → 备份 → 再改 → 恢复 → 数据回到备份状态，且自动生成安全副本 | ✅ |

## 2. 浏览器端验证

| 项目 | 方法 | 结果 |
|------|------|------|
| 页面无 JS 报错 | Puppeteer 监听 console / pageerror（5 个页面） | ✅ 0 错误 |
| 桌面端无横向溢出 | 1440px：scrollWidth == innerWidth | ✅ |
| 移动端无横向溢出 | 390px：scrollWidth == innerWidth | ✅ |
| 路由直达刷新可用 | 直接访问 `/settings` 等地址不 404 | ✅ |
| 静态资源加载 | index.html 与 assets/*.js 均 200 | ✅ |

## 3. 持久化与重启验证

| 步骤 | 结果 |
|------|------|
| 修改作息「起床 06:45 → 06:40」 | ✅ 返回新值 |
| 关闭服务进程后重启 | ✅ 页面仍显示 06:40 |
| 数据库文件大小 | 184 KB（16 张表 + 初始数据） |

## 4. 启动脚本验证

| 项目 | 结果 |
|------|------|
| `start.bat` 中文提示不乱码（GBK + chcp 936） | ✅ |
| 端口被占用时自动顺延并提示 | ✅ 已实现（8800 → 8801…） |
| 浏览器自动打开 | ✅ 1.8 秒后触发 |
| `backup.bat` 在服务运行时执行 | ✅ 生成 backup_YYYYmmdd_HHMMSS 目录 |

## 5. 待验证（需要你在目标机器上确认）

| 项目 | 原因 |
|------|------|
| Win7 浏览器版本 ≥ 80 | 体检报告显示"Edge 版本读取失败"，需跑 `scripts\env_check.bat` 确认 |
| Win7 上 Kaspersky 是否拦截 | 便携版无 exe，理论上不拦；实际需观察 |
| Win7 启动耗时 | i3-4170 + 1.3GB 可用内存，预计 5–10 秒 |

## 6. 便携版打包验证

| 步骤 | 结果 |
|------|------|
| `python scripts/package.py` 生成 `dist/WorkLifeOS-0.1.0-portable.zip` | ✅ 18.2 MB / 2335 个文件 |
| 压缩包内文件名全部为 ASCII（避免 Win7 解压中文乱码） | ✅ 0 个非 ASCII 条目 |
| 解压到全新目录（模拟另一台电脑）直接运行 | ✅ 自动建库、页面 200、接口正常 |
| 独立数据目录 | ✅ 在解压目录下生成 data\worklifeos.db，不依赖原目录 |

## 7. 已知限制（Phase 1 有意为之）

1. 任务/日历/项目/AI/复盘/数据页为阶段说明页，不含业务功能——避免半成品。
2. 时区固定为本机本地时间，暂不支持跨时区。
3. 单用户，无登录（本地回环地址访问）；上云所需的认证开关已预留（`auth_enabled`）。
4. AI 仅支持连通性测试，不产生任何建议（Phase 5 交付）。
