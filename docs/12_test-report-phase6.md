# Phase 6 测试报告 · 双空间（LifeOS / WorkOS）

- 版本：v0.6.0
- 阶段：Phase 6 · 双空间
- 测试日期：2026-11-30
- 结论：**通过**（后端自动化 83 项全绿，其中本阶段新增 17 项；浏览器端 8 个页面 × 2 种宽度无溢出、无控制台报错；便携包解压即用）

---

## 一、这一阶段要解决的 5 件事

| 你的反馈 | 落地成了什么 | 验证方式 |
|----------|--------------|----------|
| AI 只能查不能改，改了还怕不一致 | AI 可改任务/项目/里程碑/日程共 **13 类动作**，一次可给多条，后一条能用「第几条的产物」指向前面新建的对象；执行完自动做一致性收口 | 自动化 5 项 + 浏览器真实点击 1 轮 |
| 产品名要改成 Work-Life OS | 目录 `D:\WorkLifeOS`、库文件 `worklifeos.db`、环境变量 `WLO_*`、界面标题、文档、脚本全部改完；老库 `lifeos.db` 自动改名承接，数据不丢 | 启动日志 + 库文件实测 |
| LifeOS / WorkOS 要能切，日程允许冲突但要提示 | 顶栏开关一键切换；两边时间重叠**允许保存**并给提示；对方空间的块只显示「该时间段已被占用」 | 自动化 7 项 + 截图 |
| 字看着发虚 | 关掉会禁用 ClearType 的抗锯齿设置、字号全部取整、灰色从 400 提到 500（对比度 2.9:1 → 4.6:1） | 计算样式实测 + 1×/2× 截图 |
| 多端同步要方案，不要开发 | 交付 `docs/13_sync-options.md`：6 个方案 × 9 个维度对比 + 成本 + 推荐路径，**没动一行代码** | 文档评审 |

---

## 二、后端自动化：83 项全通过

```
tests/test_phase1.py   11 passed
tests/test_phase2.py   20 passed
tests/test_phase3.py   15 passed
tests/test_phase4.py    7 passed
tests/test_phase5.py   13 passed
tests/test_phase6.py   17 passed   ← 本阶段新增
-----------------------------
合计                    83 passed
```

### 本阶段 17 项明细

| # | 用例 | 验的是什么 |
|---|------|-----------|
| 1 | `test_tasks_are_isolated_between_spaces` | 工作空间建的任务，在生活空间列表里查不到，反之亦然 |
| 2 | `test_stats_are_per_space` | 统计数字按空间各算各的，不混 |
| 3 | `test_calendar_masks_other_space_details` | 生活视角看工作空间的块：标题变成「该时间段已被占用」，备注/类型/任务/领域全为 null |
| 4 | `test_work_space_sees_own_details_and_masks_life` | 反方向同样成立；自己的块标题、类型正常显示 |
| 5 | `test_cross_space_overlap_allowed_with_hint` | 跨空间重叠**不拦**（code=0），返回 `cross_space` 提示，文案含「占用」 |
| 6 | `test_same_space_conflict_still_blocks` | 同一空间内重叠仍然返回 40901，需要确认 |
| 7 | `test_unscheduled_list_is_per_space` | 日历右侧「待安排」列表按空间过滤 |
| 8 | `test_template_blocks_visible_in_both_spaces` | 作息模板块是共享的，两边都能看见（否则时间轴会空一半） |
| 9 | `test_projects_are_isolated` | 项目按空间隔离 |
| 10 | `test_ai_bundle_links_new_project_and_milestone` | 「新建项目 + 给它加里程碑」两条动作靠 `target_index` 串起来，不用编 id |
| 11 | `test_ai_split_task_creates_subtasks` | 拆任务真的生成 3 个子任务；任务没估过时，子任务时长合计回写任务（30+40+50=120） |
| 12 | `test_ai_bundle_blocks_duplicate_field_edit` | 两条动作改同一个字段 → 第二条标无效并说明「会互相覆盖」 |
| 13 | `test_ai_schedule_keeps_task_and_event_in_sync` | 排期后任务与日历块时间一致，`repair` 里有同步记录 |
| 14 | `test_ai_context_excludes_other_space` | 发给模型的上下文里不含另一空间的任何内容（不只是界面遮挡） |
| 15 | `test_ai_suggestions_are_isolated_between_spaces` | AI 建议卡片本身也按空间隔离，工作任务标题不会出现在 LifeOS 的建议列表里 |
| 16 | `test_task_can_move_between_spaces` | 建错空间能搬：任务换空间后从原空间消失，已排期的日历块跟着换空间 |
| 17 | `test_task_cannot_leave_project_space` | 任务挂在别的空间的项目下时，直接搬会被拦下并说明原因 |

> 第 15 项是补漏时发现的真问题：最初建议列表没做空间过滤，在 LifeOS 里能看到 WorkOS 的建议卡（标题里带工作任务名）。已修，并加了用例守住。

---

## 三、浏览器端（真实 Edge，无头模式）

| 检查 | 结果 |
|------|------|
| 8 个页面 × 宽度 390 / 1440 | 无横向溢出、无控制台错误 |
| 日历日视图 · 生活空间 | 看到「看牙医」，工作空间的「项目周会」显示为灰色斜纹「该时间段已被占用」 |
| 日历日视图 · 工作空间 | 看到「项目周会」，生活空间的「看牙医」同样只剩占位 |
| 手机宽度 390 | 顶栏空间开关不换行、可点，时间轴不溢出 |
| AI 拆分建议卡片 | 显示「子任务（空）→ 整理数据 40 分钟 / 写提纲 30 分钟 / 做页面 50 分钟」 |
| 任务详情 · 空间开关 | 「属于哪个空间 LifeOS / WorkOS」，点另一个 → 库里立刻改，原空间列表消失、新空间能看到 |

### 真实点击的一轮联动（不是断言，是真的点）

点「执行选中」后，同一批数据在四个地方同步变化：

```
子任务: 整理数据, 写提纲, 做页面      ← 任务页
预计耗时: 120                        ← 任务自己从「未估算」变成 120（子任务合计）
计划时间: 2026-12-01 09:30 → 11:30   ← 任务详情
日历块: 准备季度汇报 09:30-11:30      ← 日历页，与上面完全对齐
控制台错误: 无
```

截图见 `screenshots/space-life.png`、`space-work.png`、`space-switch-mobile.png`、`ai-split-desktop.png`、`ai-split-applied.png`。

---

## 四、改名与数据迁移

| 项 | 改前 | 改后 |
|----|------|------|
| 安装目录 | `D:\AILifeOS` | `D:\WorkLifeOS` |
| 数据库文件 | `lifeos.db` | `worklifeos.db` |
| 环境变量 | `LIFEOS_*` | `WLO_*` |
| 便携包 | `LifeOS-0.5.0-portable.zip` | `WorkLifeOS-0.6.0-portable.zip` |
| 界面标题 | LifeOS | Work-Life OS |

老库迁移是**搬**不是重建：`lifeos.db`、`-wal`、`-shm` 三个文件一起改名，启动时检测到新名字不存在、老名字存在才动手，只做一次。实测改名后任务数、日程数、设置项全部还在。

> 产品名与模式名的关系已在界面和文档里写清楚：**Work-Life OS 是产品名，LifeOS / WorkOS 是它下面两个可切换的空间**。

---

## 五、便携包验收

解压到临时目录（不带任何开发环境），只留 Python 运行时：

| 检查 | 结果 |
|------|------|
| 解压后目录结构 | `start.bat` / `runtime` / `backend` / `web` / `data` / `docs` / `scripts` 齐全 |
| 首次启动建库 | 自动生成 `data\worklifeos.db`，无需手动初始化 |
| 健康检查 | `version=0.6.0`、`phase=Phase 6 · 双空间`、`python=3.8.10` |
| 页面打开 | 标题「Work-Life OS · 个人生活管理系统」 |
| 建任务并跨空间查询 | 工作空间建的「打包验收任务」在工作空间列表可见，生活空间 total=0 |
| 搬空间（包内实测） | 任务从 WorkOS 搬到 LifeOS 后，日历块一起搬走；WorkOS 再看同一天 → 只剩「该时间段已被占用」（`masked=true`） |
| 体积 | 21.5 MB / 2381 个文件 |

验收完成后临时目录与测试数据已清理，交付的是干净库。

---

## 六、已知限制（不影响使用，但要知道）

1. **跨空间只看得到「被占用」**：这是设计如此，不是 bug。想知道对面是什么事，切过去看。
2. **冲突提示是「时间段重叠」**：只要时间交叠就会提示，不看内容轻重。两件事都很重要时，需要你自己判断。
3. **拆任务不会自动把子任务排进日历**：AI 会在同一条建议里再给一条排期动作，两条都勾选才会落到日历上；只勾拆任务就只拆。
4. **子任务时长只有合计意义**：子任务本身不单独计时，合计会写回任务预计耗时（仅当任务原本没有估时）。
5. **AI 建议按空间隔离**：切换空间后看到的是另一批建议，之前的建议不会被删，切回去还在。
6. **老建议（v0.5 时期生成）默认归到 LifeOS**：那时候还没有空间概念，如果要处理它们，切到 LifeOS 看。

---

## 七、怎么自己复核

```bat
cd D:\WorkLifeOS\backend
..\runtime\python\python.exe -m pytest -q
```

浏览器端（需要 Node，仅开发用）：

```bat
cd D:\WorkLifeOS\frontend
node scripts/check-overflow.mjs
node scripts/screenshots-space.mjs
```
