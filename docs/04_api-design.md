# Phase 0 交付物 04｜API 接口设计（/api/v1）

## 0. 全局约定

**统一响应包络**：
```json
// 成功
{ "code": 0, "data": { ... }, "message": "ok" }
// 失败
{ "code": 40001, "data": null, "message": "due_date 不能早于今天" }
```

**错误码约定**：0 成功 | 40000 参数校验失败 | 40401 资源不存在 | 40901 时间冲突 | 40902 计划过载警告(非阻断) | 42201 AI 输出格式校验失败 | 50301 AI 服务不可用（此时基础功能不受影响）。

**权限**：本地单用户，无登录体系；预留中间件位（局域网令牌后期接入）。

**通用校验规则**：时间必须带时区；estimated_duration ∈ [1, 600] 分钟；priority ∈ {P0..P3}；status 流转白名单（如 done 只能来自 todo/in_progress）；删除项目/领域需 `?confirm=true`。

---

## 1. 领域 /api/v1/domains
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/domains` | 列表（含隐藏） |
| POST | `/domains` | body: `{name, color?, icon?, sort_order?}` |
| PUT | `/domains/{id}` | 编辑/隐藏 `{"is_hidden": true}` |
| DELETE | `/domains/{id}?confirm=true` | 软删除；属下任务 domain_id 置空 |

## 2. 任务 /api/v1/tasks
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/tasks?status=&domain_id=&project_id=&priority=&due_before=&q=` | 筛选列表 |
| POST | `/tasks` | 最简：`{title}`（其余字段有默认值）→ 默认 status=inbox, source=quick |
| GET | `/tasks/{id}` | 详情（含子任务、耗时记录、延期历史） |
| PUT | `/tasks/{id}` | 部分更新任意字段 |
| DELETE | `/tasks/{id}?confirm=true` | 删除（重要操作二次确认） |
| POST | `/tasks/{id}/complete` | → done，记录 completed_at |
| POST | `/tasks/{id}/defer` | body: `{new_due, reason?}` → deferred，记录 deferred_from |
| POST | `/tasks/{id}/cancel` | → cancelled |
| POST | `/tasks/{id}/subtasks` | `{title, sort_order?}` |
| PUT | `/tasks/{id}/subtasks/{sid}` | 更新/勾选完成 |
| POST | `/tasks/{id}/time-entries` | `{start, end}` 或 `{minutes, date}` 记录实际耗时 |

**状态机**：inbox → todo/deferred/cancelled；todo ↔ in_progress；todo/in_progress → done。非法流转返回 40000 并说明。

## 3. 项目 /api/v1/projects
GET `/projects` · POST `{name, domain_id, goal?, due_date?}` · GET/PUT/DELETE `/projects/{id}`（DELETE 需 confirm，不删任务与历史复盘）
POST/GET/PUT/DELETE `/projects/{id}/milestones`（阶段/里程碑 CRUD）
GET `/projects/{id}/progress` → `{progress, by_stage: [{milestone_id, done, total}]}`（真实计算）

## 4. 日历 /api/v1/calendar
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/calendar/events?start=&end=` | 区间日程（含作息模板） |
| POST | `/calendar/events` | `{title?, task_id?, start, end, event_type, is_fixed?, buffer_minutes?}`；服务端自动冲突检测 |
| PUT/DELETE | `/calendar/events/{id}` | 修改/删除；改时间同样过冲突检测 |
| POST | `/calendar/conflicts` | body: `{start, end, exclude_id?}` → 冲突列表（前端拖拽前预检） |
| GET | `/calendar/load?date=` | 当日计划负荷 `{planned_minutes, capacity, ratio}`（>80% 返回 warning 字段） |
| POST | `/calendar/apply-template` | `{date}` 将固定作息模板铺入当日 |

## 5. 收尾 / 复盘 / 记录
| 方法 | 路径 | 说明 |
|------|------|------|
| GET/POST | `/daily-reviews?date=` | 每日收尾记录（每日期唯一）；未完成项存 JSON，**由用户手动**转入待安排，无自动搬运接口 |
| GET/POST | `/shutdown-records?date=` | 收尾清单 5 问记录 |
| GET/POST | `/worry-records` | 担忧 `{content, need_action, next_review_at?, related_task_id?}` |
| PUT | `/worry-records/{id}` | 状态流转 open→resolved/archived |
| GET/POST | `/energy-logs?date=` | 精力/睡眠/压力（可空字段） |
| GET | `/weekly-reviews?week_start=` | 当周统计快照（完成/延期/临时任务/时间投入——从任务与日程实时聚合） |
| POST | `/weekly-reviews` | 保存用户答案与编辑后周报 |
| GET | `/insights/summary?range=` | Insights 页各图表聚合数据（时间分配/完成趋势/延期趋势/临时占比/计划vs实际） |

## 6. AI /api/v1/ai
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/ai/health` | 配置连通性测试（不消耗对话） |
| POST | `/ai/plan-day` | body: `{date, energy?}` → ai_suggestion(pending)。请求前返回"将发送的数据清单" |
| POST | `/ai/analyze-task` | body: `{task_id 或 raw_text}` → 紧急度/重要性评估、对当日计划影响 |
| POST | `/ai/propose-reschedule` | body: `{date, scenario: "overtime"|"tired"|"urgent_task", params}` → 重排建议 |
| POST | `/ai/review-week` | body: `{week_start}` → 周报（facts/insights/suggestions 分段） |
| POST | `/ai/suggestions/{id}/approve` | **执行变更前服务端再次校验目标对象当前状态**，防止对象已变 |
| POST | `/ai/suggestions/{id}/reject` | 记录拒绝 |
| POST | `/ai/suggestions/{id}/modify` | body: 用户修改后的 action → 按修改值执行 |
| GET/DELETE | `/ai/conversations` `/ai/conversations/{id}` | 对话查看/删除（隐私要求） |

**AI 建议结构（所有接口统一）**：
```json
{
  "summary": "一句话",
  "observations": ["事实观察…"],
  "recommendations": ["建议…"],
  "proposed_actions": [{
    "object_type": "task|calendar_event", "object_id": "…",
    "field": "planned_start", "old_value": "…", "new_value": "…",
    "reason": "理由"
  }],
  "affected_items": ["…"],
  "warnings": ["…"]
}
```
后端 Pydantic 校验失败 → 42201 → 降级为纯文本展示（不可执行）。

## 7. 设置与备份
| 方法 | 路径 | 说明 |
|------|------|------|
| GET/PUT | `/settings` | 键值配置；API Key 仅接受写入，**任何读取不回传** |
| POST | `/settings/ai/test` | 用当前配置测试连通 |
| GET/PUT | `/settings/rules` | 个人规则库（enabled 开关） |
| POST | `/backup/export` | 全量导出 JSON 文件 |
| POST | `/backup/import` | 校验后导入，失败不落库 |
| GET | `/backup/list` · POST `/backup/create` · POST `/backup/restore` | 备份列表/创建/恢复 |
