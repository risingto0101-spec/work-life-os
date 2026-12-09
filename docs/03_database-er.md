# Phase 0 交付物 03｜数据库 ER 设计与字段说明

---

## 1. ER 总览图

```
users(1条默认记录)
  │ 1:N                          ┌──────────── ai_conversations ──── ai_messages
  ▼                              │                        (conversation_id)
domains ──1:N── projects ──1:N── milestones          │
  │ 1:N           │ 1:N                              │
  ▼               ▼                                  │
tasks ──1:N── subtasks                        ai_suggestions
  │ N:M→ calendar_events (task_id 关联,事件可独立存在) │
  │                                                  │
  ├──── 1:N → time_entries(可选: 实际耗时明细)          │
  ▼                                                  │
daily_reviews(每日收尾/记录)   worry_records(担忧)      │
weekly_reviews(周复盘)         energy_logs(精力)       │
                              app_settings(键值配置) ──┘
```

关系要点：
- `tasks.project_id` 可空 → 项目删除时任务 project_id 置 NULL，**不级联删除任务**；复盘记录与项目通过快照字段冗余，项目删除不影响历史复盘。
- `calendar_events.task_id` 可空 → 日程可独立于任务存在（如固定作息）；任务删除时关联日程转为"无任务日程"并提示用户。
- 所有表含 `id(TEXT, UUID)`, `created_at`, `updated_at`（ISO8601 本地时间+时区偏移存储）。
- 重要表（tasks/projects/calendar_events/domains）含 `deleted_at` 软删除字段。

## 2. 表字段说明（核心表）

### tasks 任务
| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT PK | UUID |
| title | TEXT NOT NULL | 标题（快速新增必填项） |
| description | TEXT | 描述，可空 |
| domain_id | TEXT FK→domains | 领域，可空（Inbox 中可未分类） |
| project_id | TEXT FK→projects | 项目，可空 |
| priority | TEXT | P0/P1/P2/P3，用户手动设置，默认 P2 |
| urgency / importance | INTEGER | 0/1，四象限坐标，用户手动设置 |
| estimated_duration / actual_duration | INTEGER | 分钟；实际耗时由番茄钟/手动录入 |
| due_date | DATETIME | 截止时间，可空 |
| planned_start / planned_end | DATETIME | 计划时间块（与日历联动） |
| status | TEXT | inbox/todo/in_progress/done/deferred/cancelled |
| source | TEXT | quick/inbox/ai/project/repeat（来源追踪临时任务占比） |
| repeat_rule | TEXT | 重复规则 JSON（RRULE，可空） |
| completed_at / deferred_from | DATETIME | 完成时间 / 延期前原计划（复盘用） |

### calendar_events 日程
start/end(必填), title, event_type(work/study/family/life/rest/sleep/other), task_id(可空), is_fixed(是否作息模板), buffer_minutes, conflict_checked_at。

### projects / milestones
projects: name, domain_id, description, goal(目标成果), start_date, due_date, status(planning/active/paused/done/cancelled), progress(冗余缓存,由子任务实时计算)。
milestones: project_id, name, due_date, completed_at, sort_order。项目阶段 = milestone 的 name 分组。

### shutdown_records 工作收尾
date(唯一), done_summary, unfinished_items(JSON: 转入待安排列表), tomorrow_must(必须处理项), need_confirm(需领导/同事确认项), top3_tomorrow(JSON), created_at。

### worry_records 担忧记录
content, need_action(BOOL), next_review_at(下次处理时间), related_task_id, status(open/resolved/archived)。

### weekly_reviews 每周复盘
week_start/week_end, answers(JSON: 6 个引导问题), ai_report(JSON: facts/insights/suggestions 分段), user_edited_report(TEXT 编辑后最终版), data_snapshot(JSON 当周统计快照)。

### energy_logs 精力/睡眠（自愿记录）
date, sleep_quality(1-5,可空), energy(1-5,可空), stress(1-5,可空), note。

### ai_conversations / ai_messages / ai_suggestions
- conversations: title, scene(plan_day/analyze_task/reschedule/review_week/free_chat), created_at。
- messages: conversation_id, role(user/assistant/system), content(JSON/TEXT), tokens。
- suggestions: conversation_id, scene, payload(JSON: summary/observations/recommendations/proposed_actions/warnings), **status(pending/approved/rejected/modified)**, decided_at —— 完整审计链。

### app_settings
key(TEXT PK) / value(JSON)。覆盖：作息模板、工作日、80/20 比例、缓冲时长、个人规则库（数组，含 enabled 状态）、AI 配置引用、发送数据范围等。API Key 存 `data\settings.json`（不进数据库、不进前端）。

### domains 领域
name, color, icon, sort_order, is_hidden(隐藏不删除，保历史数据)。

### users
仅 1 条默认记录，预留多用户扩展：name, timezone, preferences(JSON)。

## 3. 索引与迁移

- 索引：tasks(status), tasks(due_date), tasks(domain_id), tasks(project_id), calendar_events(start,end), ai_suggestions(status), energy_logs(date)。
- Alembic 管理全部结构变更；首次启动自动 `upgrade head`。
- 时间存储统一 `ISO8601 + 时区偏移`（如 `2026-11-30T20:00:00+08:00`），避免 Windows 时区歧义。
