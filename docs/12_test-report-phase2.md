# 测试报告 · Phase 2（v0.2.0）

> 测试环境：Windows 10 22H2 / Python 3.8.10（便携运行时）/ Edge 130 无头浏览器
> 测试时间：2026-11-30
> 测试数据：独立演示库（`WLO_DATA_DIR` 指向临时目录），**未使用真实数据**

## 1. 自动化测试（pytest）

命令：`runtime\python\python.exe -m pytest backend\tests -q`
结果：**31 passed, 0 failed**（Phase 1 的 11 项 + Phase 2 新增 20 项，耗时 3.3s）

### Phase 2 新增用例

| # | 用例 | 验证内容 | 结果 |
|---|------|----------|------|
| 1 | test_quick_capture_goes_to_inbox | 只传 title → status=inbox、source=quick、P2，标题自动去空格 | ✅ |
| 2 | test_empty_title_rejected | 空标题/纯空格被拒绝，提示含「标题」 | ✅ |
| 3 | test_invalid_priority_rejected | P9 被拒绝，提示列出 P0–P3 | ✅ |
| 4 | test_update_fields_and_quadrant | 优先级/估时/截止/描述落库；象限 q2→q4 正确转换 | ✅ |
| 5 | test_duration_validation | 负数、超过 1440 分钟均被拒绝 | ✅ |
| 6 | test_status_flow_and_complete | inbox→进行中→已完成，写入 completed_at 与实际耗时；重复完成被拒；已完成不能延期；重新打开清空完成时间 | ✅ |
| 7 | test_illegal_transition_blocked | done→inbox 被拒绝且提示「不能从…」 | ✅ |
| 8 | test_defer_records_reason_and_count | 延期次数累加、原因保留、deferred_from 记录原定时间、新截止生效 | ✅ |
| 9 | test_cancel_and_reopen | 取消→已完成/取消 语义；cancelled→inbox 拒绝、→todo 允许 | ✅ |
| 10 | test_subtasks_crud | 子任务增/改/勾选/删，进度计数准确，空标题拒绝 | ✅ |
| 11 | test_time_entry_accumulates | 25+15 分钟累加为 40；start/end 计算出 30 分钟；反向时间被拒 | ✅ |
| 12 | test_filters | 优先级、领域、关键词、象限、多状态、无领域筛选均正确 | ✅ |
| 13 | test_overdue_detection_and_filter | 逾期判定、逾期筛选；完成后不再计入逾期 | ✅ |
| 14 | test_sort_smart_puts_in_progress_first | 进行中排在待整理之前 | ✅ |
| 15 | test_stats_shape | 统计字段完整，6 个状态键齐全 | ✅ |
| 16 | test_bulk_actions | 批量完成 2 项、取消 1 项；重复完成计入失败而不影响其他；批量删除后不可见 | ✅ |
| 17 | test_soft_delete_keeps_rows | 未确认拒绝删除；确认后列表不可见但数据库仍有记录且 deleted_at 已写 | ✅ |
| 18 | test_persistence_across_new_session | 新会话直接查库，标题/优先级/重要性都在 | ✅ |
| 19 | test_dashboard_reflects_tasks | 今天到期的任务出现在首页数据里 | ✅ |
| 20 | test_projects_options_endpoint | 项目下拉接口可用（Phase 4 扩展为完整 CRUD） | ✅ |

## 2. 浏览器端交互测试（Puppeteer 真实点击，非截图）

| # | 操作 | 验证 | 结果 |
|---|------|------|------|
| 1 | 在快速记录框输入并回车 | 接口新增 1 条任务，输入框清空 | ✅ |
| 2 | 新任务默认状态 | status=inbox | ✅ |
| 3 | 点列表第一行的完成圆点 | 已完成计数 1 → 2 | ✅ |
| 4 | 点任务行打开详情 | 抽屉出现子任务输入框 | ✅ |
| 5 | 抽屉里加子任务并回车 | 接口 subtask_total ≥ 1 | ✅ |
| 6 | 点「延期」→「确认延期」 | defer_count=1，status=deferred | ✅ |
| 7 | 按 Esc | 抽屉关闭 | ✅ |
| 8 | 切到「已延期」筛选 | 该任务出现在列表 | ✅ |
| 9 | 切到看板视图 | 列正常渲染 | ✅ |
| 10 | 看板拖拽卡片（待处理 → 进行中） | 接口 status=in_progress | ✅ |
| 11 | 四象限拖拽卡片（未判断 → 重要不紧急） | 接口 quadrant=q2 | ✅ |

**控制台错误：0**（桌面 1440px + 移动 390px，5 个页面）

## 3. 布局验证

| 项目 | 结果 |
|------|------|
| 桌面 1440px：scrollWidth == innerWidth | ✅ 列表/看板/四象限/详情抽屉 |
| 移动 390px：scrollWidth == innerWidth | ✅ 任务页与今日页 |
| 移动端操作按钮常显（无 hover） | ✅ 完成/开始按钮直接可见 |
| 空状态（0 条任务） | ✅ 有明确引导文案，不像报错页 |

## 4. 数据库升级验证

| 项目 | 结果 |
|------|------|
| Phase 1 旧库（0001）启动后自动补列 | ✅ tasks 表新增 defer_count / defer_reason / last_deferred_at / quadrant |
| 版本号推进 | ✅ alembic_version → 0003_task_quadrant |
| 已有数据保留 | ✅ 升级后原任务与设置未丢失 |
| 幂等 | ✅ 重复启动不重复 ALTER |

> 升级由 `app/services/db_init.py` 的 `EXTRA_COLUMNS` 在启动时完成，Win7 上不需要手工跑 alembic。

## 5. 便携版打包验证

| 步骤 | 结果 |
|------|------|
| `python scripts/package.py` | ✅ `dist/WorkLifeOS-0.2.0-portable.zip`，19.1 MB / 2354 文件 |
| 压缩包内文件名全 ASCII | ✅ 0 个非 ASCII 条目 |
| 解压到全新目录直接启动 | ✅ 自动建库、`/tasks` 路由 200、健康检查 version=0.2.0 |
| 便携版内新增任务 | ✅ 返回完整任务对象 |

## 6. 已知限制（Phase 2 有意为之）

1. 日历页仍为阶段说明页：任务的「计划开始/结束」字段已入库，但排期界面在 Phase 3。
2. 项目下拉来自只读接口，完整项目 CRUD/里程碑在 Phase 4。
3. 批量操作接口（`POST /tasks/bulk`）已实现并通过测试，界面暂未暴露多选，留给 AI 建议与 Phase 7 使用。
4. 重复任务（`repeat_rule` 字段已预留）不展开实例，Phase 6 处理。
5. 子任务全部勾完不会自动把主任务标记完成——避免「子步骤做完但主任务没交付」被误判。
6. 实际耗时目前靠手填或日历计时，番茄钟在 Phase 3 随日历一起做。

## 7. 待你在目标机器（Win7）确认

| 项目 | 原因 |
|------|------|
| Edge/Chrome 版本 ≥ 80 | 体检报告读取失败，需跑 `scripts\env_check.bat` |
| 卡巴斯基是否拦截 | 便携版无 exe，理论上不拦 |
| 拖拽在 Win7 浏览器上是否顺畅 | HTML5 拖拽需 Chrome/Edge 80+，版本够就没问题 |
