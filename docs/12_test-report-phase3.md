# 测试报告 · Phase 3（日历与排期）

> 测试环境：Windows 10 22H2 / Python 3.8.10（便携运行时）/ Edge 无头浏览器
> 测试时间：2026-11-30
> 测试数据：独立演示库（`WLO_DATA_DIR` 指向临时目录），**未使用真实数据**

## 1. 自动化测试（pytest）

命令：`runtime\python\python.exe -m pytest backend\tests -q`
本阶段新增：**15 项**（累计 46 项全部通过）

| # | 用例 | 验证内容 | 结果 |
|---|------|----------|------|
| 1 | test_create_event_ok | 正常建日程：时间窗、类型、标题落库，返回结构完整 | ✅ |
| 2 | test_invalid_time_window_rejected | 结束早于开始 / 时长异常被拒绝，不写库 | ✅ |
| 3 | test_unknown_event_type_rejected | 类型必须来自白名单，乱填报错 | ✅ |
| 4 | test_conflict_requires_confirm_and_does_not_write | **时间重叠时返回 40901 + 冲突清单，且没有写库**（不静默覆盖） | ✅ |
| 5 | test_conflict_forced_when_confirmed | 带 `force=true` 重试才真正落库 | ✅ |
| 6 | test_schedule_task_creates_block_and_syncs_task | 把任务排进日历：生成日程块，同时回写任务的计划开始/结束 | ✅ |
| 7 | test_dragging_event_updates_task_planned_time | 拖动日程块 → 任务计划时间跟着改（双向同步） | ✅ |
| 8 | test_task_planned_time_change_syncs_event | 反过来在任务里改计划时间 → 日程块跟着移动 | ✅ |
| 9 | test_unschedule_clears_both_sides | 取消排期：两边都清空，任务本身不受影响 | ✅ |
| 10 | test_schedule_with_auto_place_finds_free_slot | 「自动找空位」确实避开已有安排，返回可用时段 | ✅ |
| 11 | test_template_is_idempotent | 重复应用作息模板不会产生重复块（幂等） | ✅ |
| 12 | test_load_ratio_and_overload | 负荷比 = 计划时长 ÷ 可用容量；超过 80% 判定超载 | ✅ |
| 13 | test_month_view_groups_days | 月视图按天分组，跨天日程归属正确 | ✅ |
| 14 | test_delete_event_needs_confirm | 删除日程需 `confirm=true`，未确认不删 | ✅ |
| 15 | test_dashboard_has_calendar_block | 首页返回真实今日日程、冲突数、负荷、是否有模板 | ✅ |

## 2. 浏览器端交互测试（Puppeteer 真实拖拽，非截图）

| # | 操作 | 验证 | 结果 |
|---|------|------|------|
| 1 | 在日视图把任务块从旧位置拖到 10:00 | 松手出现冲突提示（该时段已有安排） | ✅ |
| 2 | 点「仍然安排」 | 日程落库，接口查得 `planned_start = 2026-11-30T10:00:00` | ✅ |
| 3 | 周视图检查 7 列 | 每天只显示自己的日程，没有串列 / 重复 | ✅ |
| 4 | 月视图检查 11 月 1 日 | 落在「周日」列（不是周一），单元格不串行 | ✅ |
| 5 | 移动端 390px 检查 | 无横向滚动条、无内容被裁切 | ✅ |

## 3. 本阶段发现并修复的问题

| 问题 | 原因 | 处理 |
|------|------|------|
| 任务排在上班时段被误判冲突 | 「工作」整块固定块被当成占用时间 | 容器块（`is_fixed` + `work` 类型）不参与冲突检测 |
| 任务块被压成半宽 | 与容器块布局重叠 | 容器块改为整宽背景层，任务块正常宽度 |
| 周视图 7 列显示同一份日程 | 查询缓存未按视图切换 | 按视图选择数据源 |
| 拖拽后时间变成 02:00 | Date → 字符串发生二次时区换算 | 统一用本地时间格式化 |
| 月视图 11/1 错位到周一列 | 首日前的空白格数算错 | 按「周日起始」补齐空格并补满 6 行 |
| 抽屉被压成 180px 高 | 进场动画的 `transform` 建立了新的定位上下文 | 动画只做透明度，不做位移 |

## 4. 结论

日历核心链路（建 → 排 → 拖 → 同步 → 冲突确认 → 负荷提醒）全部可用，数据落 SQLite，重启后保持。
冲突一律先问再写，不存在静默覆盖。
