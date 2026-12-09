# Phase 7 测试报告：批量迁移与时间规则

> 版本 v0.7.0 ｜ 2026-12-01 ｜ 结论：**通过**

---

## 一、这一阶段修的和做的

| 类型 | 内容 |
|---|---|
| 新功能 | 任务批量迁移：预检 → 试运行 → 执行 → 回滚，全程留痕 |
| 新功能 | 迁移历史（批次 + 逐条明细） |
| 修复 | 任务可挂到异空间项目下（项目名跨空间泄漏、进度被污染） |
| 修复 | 改项目后只算新项目进度，旧项目留着错数字 |
| 修复 | **删任务不删日历块**，日历上留点不开的「幽灵日程」 |
| 规则 | `due_date` 只做截止标记，`planned_*` 唯一驱动日历 |
| 规则 | 缺时间的任务不阻断、不代填，只列清单 + 打「待排期」标记 |

---

## 二、后端自动化：100 项全通过

```
tests/test_phase1.py   11 passed
tests/test_phase2.py   20 passed
tests/test_phase3.py   15 passed
tests/test_phase4.py    7 passed
tests/test_phase5.py   13 passed
tests/test_phase6.py   17 passed
tests/test_phase7.py   17 passed   ← 本阶段新增
-----------------------------
合计                   100 passed
```

### 本阶段 17 项明细

| # | 用例 | 守住什么 |
|---|---|---|
| 1 | `test_task_cannot_attach_to_other_space_project` | LifeOS 任务不能挂 WorkOS 项目 |
| 2 | `test_update_task_blocks_cross_space_project` | 改关联时同样拦得住 |
| 3 | `test_milestone_must_belong_to_project` | 阶段必须属于所选项目 |
| 4 | `test_progress_cached_refreshes_on_both_projects` | 任务挪项目，甲乙两边进度都重算 |
| 5 | `test_preview_classifies_tasks` | 预检分出可迁/跳过，并说明原因 |
| 6 | `test_dry_run_writes_nothing` | 试运行不落库、不产生批次 |
| 7 | `test_migration_moves_task_and_event_together` | 任务、子任务、日历块一起走，原空间只剩「被占用」 |
| 8 | `test_migration_is_idempotent` | 重复迁移不产生第二个日历块 |
| 9 | `test_missing_time_is_listed_not_fabricated` | 缺时间只列清单，迁过去仍为空 |
| 10 | `test_cross_space_project_needs_fix` | 挂本项目时不硬搬，说明「先取消关联」 |
| 11 | `test_bad_time_window_blocks_batch` | 时间非法阻断整批 |
| 12 | `test_rollback_restores_space_and_events` | 回滚连日历块一起复原；二次回滚被拒 |
| 13 | `test_rollback_skips_manually_moved_task` | 期间手工改过的不被覆盖 |
| 14 | `test_task_already_in_target_space_is_skipped` | 已在目标空间的跳过，不报错 |
| 15 | `test_target_conflict_is_only_a_hint` | 目标空间撞车仅提示，照常迁移 |
| 16 | `test_batch_log_records_every_selected_task` | 日志条数 = 选中条数（含跳过） |
| 17 | `test_delete_task_also_removes_its_calendar_block` | 删任务不留幽灵日程 |

---

## 三、浏览器端实测（真点，不是接口）

脚本 `frontend/scripts/e2e-migrate.mjs`，Edge 无头 + 2× 缩放。

| 步骤 | 结果 |
|---|---|
| 点「批量迁移」进入选择模式 | 行首变方形勾选框，抬头按钮变「退出选择」 |
| 勾选 2 条 | 选中行浅靛底，底部条显示「已选 2 项」 |
| 打开迁移面板 | 四格统计：可迁移 2 / 跳过 0 / 需处理 0 / 阻断 0 |
| 缺时间提示 | 「缺截止时间 2 条」「缺执行时间 1 条（不会生成日历块）」 |
| 点「试运行」 | 「将改动 2 条任务、1 个日历块；跳过 0 条」，数据未变 |
| 点「迁移 2 条」 | 结果页「已迁移 2 条任务到 WorkOS，1 个日历块一起换了空间」 |
| 换到 WorkOS 看列表 | 2 条都在 |
| WorkOS 日历 12-08 | 1 个块，标题正常 |
| LifeOS 日历同一天 | 1 个块，标题「该时间段已被占用」 |
| 控制台 | 无报错 |

截图：`docs/screenshots/migrate-select.png`、`migrate-preview.png`、`migrate-dryrun.png`、`migrate-done.png`

---

## 四、不丢 / 不重 / 不串 的三组核对

| 维度 | 怎么验的 | 结果 |
|---|---|---|
| **不丢** | 迁移前后逐字段对比 `title / description / priority / status / due_date / planned_* / domain_id / subtasks`；日历块条数一致 | 全一致 |
| **不重** | 同一批连点两次迁移 | 第二次 moved=0，事件仍 1 条 |
| **不串** | 迁完后在源空间看原时段 | 只剩「该时间段已被占用」，无标题、无备注、点不开 |

---

## 五、发现并修掉的遗留问题

**删任务不删日历块。** 老版本 `delete_task` 只软删任务和子任务，`calendar_events` 里对应的块原样留着。表现是：任务删掉了，日历上还挂着一块——点开找不到任务，删也删不掉。

修法两层：

1. `delete_task` 同步软删 `task_id` 指向它的日历块；
2. 启动时跑一次幂等清理，把历史遗留的孤儿块一并软删（`_cleanup_orphan_events`）。

实测：清理前库里有 2 条孤儿块，重启后归零。

---

## 六、边界与已知限制

| 项 | 说明 |
|---|---|
| 单批上限 | 500 条，超出提示分批（保护单事务时长） |
| 跨空间挂靠项目 | 不自动解绑，列为「需处理」让用户决定——自动解绑等于悄悄改数据 |
| 项目批量迁移 | 本期未做，只有任务；单条项目改空间沿用详情页 |
| 已完成/已取消 | 不迁移，历史统计归属留在原空间 |
| 标签/提醒/通知/负责人 | 明确不做，见 PRD 第二节 |
| 迁移历史位置 | 本期只在接口层（`GET /migrations`），设置页卡片排到下一阶段 |
