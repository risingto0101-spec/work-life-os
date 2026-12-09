export type Envelope<T> = {
  code: number;
  data: T;
  message: string;
};

export class ApiError extends Error {
  code: number;
  data: any;
  constructor(code: number, message: string, data?: any) {
    super(message);
    this.code = code;
    this.data = data;
  }
}

/** 当前空间（life / work）。放在模块级，是因为每个请求都要带上，
 *  服务端据此过滤数据并把另一空间的内容脱敏成「该时间段已被占用」。 */
export type Space = "life" | "work";
const SPACE_KEY = "worklifeos.space";

export function currentSpace(): Space {
  try {
    const saved = window.localStorage.getItem(SPACE_KEY);
    if (saved === "work" || saved === "life") return saved;
  } catch {
    /* 隐私模式下 localStorage 可能不可用 */
  }
  return "life";
}

export function setCurrentSpace(space: Space) {
  try {
    window.localStorage.setItem(SPACE_KEY, space);
  } catch {
    /* 忽略 */
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch("/api/v1" + path, {
    headers: {
      "Content-Type": "application/json",
      "X-Space": currentSpace(),
    },
    ...init,
  });
  if (!res.ok) {
    throw new ApiError(res.status, "请求失败（" + res.status + "）");
  }
  const payload = (await res.json()) as Envelope<T>;
  if (payload.code !== 0) {
    // 40901 = 日程冲突：需要把冲突清单带回给界面做二次确认
    throw new ApiError(payload.code, payload.message || "操作失败", payload.data);
  }
  return payload.data;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

// ---------- 类型 ----------
export type Schedule = {
  wake: string;
  leave_home: string;
  arrive_office: string;
  breakfast_end: string;
  lunch_start: string;
  lunch_end: string;
  work_end: string;
  home_arrive: string;
  dinner_end: string;
  free_start: string;
  free_end: string;
  wash_before: string;
  shutdown_minutes: number;
};

export type SettingsPayload = {
  profile: { name: string; timezone: string };
  work: { workdays: number[]; weekend: number[]; overtime_until: string };
  schedule: Schedule;
  planning: {
    max_core_tasks: number;
    load_ratio: number;
    buffer_minutes: number;
    allow_fill_weekend: boolean;
  };
  rules: Rule[];
  ai: {
    enabled: boolean;
    provider_label: string;
    base_url: string;
    model: string;
    temperature: number;
    timeout_seconds: number;
    send_scope: Record<string, boolean>;
    has_key: boolean;
    key_hint: string;
  };
  system: { schema_version: number };
};

export type Rule = {
  id: string;
  text: string;
  enabled: boolean;
  builtin?: boolean;
};

export type Domain = {
  id: string;
  name: string;
  color: string;
  icon: string | null;
  sort_order: number;
  is_hidden: boolean;
};

export type DashboardSummary = {
  today: string;
  weekday: string;
  is_workday: boolean;
  greeting_name: string;
  counts: {
    domains: number;
    open_tasks: number;
    active_rules: number;
    inbox: number;
    overdue: number;
    today_due: number;
    completed_today: number;
  };
  tasks: Task[];
  core_overload: boolean;
  schedule: Record<string, string>;
  planning: { max_core_tasks: number; load_ratio: number; buffer_minutes: number };
  calendar: {
    events: CalendarEvent[];
    conflicts: CalendarConflict[];
    load: DayLoad;
    is_overloaded: boolean;
    has_template: boolean;
  };
  ai: { enabled: boolean; configured: boolean; model: string };
  generated_at: string;
};

// ---------------- 任务 ----------------

export type TaskStatus = "inbox" | "todo" | "in_progress" | "done" | "deferred" | "cancelled";
export type Priority = "P0" | "P1" | "P2" | "P3";
export type Quadrant = "q1" | "q2" | "q3" | "q4";

export type Subtask = {
  id: string;
  title: string;
  is_done: boolean;
  sort_order: number;
};

export type Task = {
  id: string;
  title: string;
  description: string | null;
  status: TaskStatus;
  status_label: string;
  priority: Priority;
  priority_label: string;
  urgency: number;
  importance: number;
  quadrant: Quadrant | null;
  quadrant_label: string;
  domain_id: string | null;
  domain_name: string | null;
  domain_color: string | null;
  project_id: string | null;
  project_name: string | null;
  milestone_id: string | null;
  estimated_duration: number | null;
  actual_duration: number | null;
  due_date: string | null;
  planned_start: string | null;
  planned_end: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  deferred_from: string | null;
  defer_count: number;
  defer_reason: string | null;
  last_deferred_at: string | null;
  source: string;
  space: "life" | "work";
  repeat_rule: string | null;
  subtask_total: number;
  subtask_done: number;
  missing_time: ("due_date" | "planned")[];
  subtasks: Subtask[];
  is_overdue: boolean;
  due_bucket: "overdue" | "today" | "tomorrow" | "this_week" | "later" | "none";
};

export type TaskStats = {
  by_status: Record<TaskStatus, number>;
  quadrants: Record<string, number>;
  open_total: number;
  overdue: number;
  today_due: number;
  completed_today: number;
  deferred_total: number;
  inbox: number;
  max_core_tasks: number;
  core_overload: boolean;
};

export type ProjectOption = {
  id: string;
  name: string;
  domain_id: string | null;
  status: string;
  due_date: string | null;
};

export type SystemInfo = {
  app: string;
  version: string;
  phase: string;
  python: string;
  platform: string;
  host: string;
  port: number;
  auth_enabled: boolean;
  data_dir: string;
  db_path: string;
  db_size_bytes: number;
  time: string;
};

export type BackupItem = {
  id: string;
  created_at: string | null;
  reason: string | null;
  size_bytes: number;
};

// ---------------- AI ----------------

export type AiAction = {
  kind: string;
  kind_label: string;
  target_id: string | null;
  target_title: string | null;
  reason: string;
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  stale: boolean;
  invalid: boolean;
  message: string;
  applied?: boolean;
  apply_message?: string;
  /** 这条动作要落进哪个空间。null 表示判不出来，必须由用户选。 */
  space?: "life" | "work" | null;
  space_source?: "rule" | "ai" | "user" | "object";
  space_reason?: string;
  space_confidence?: number;
  space_need_confirm?: boolean;
  space_conflict?: boolean;
};

export type AiRecommendation = { title: string; detail: string; why: string };

export type AiSuggestion = {
  id: string | null;
  status: "pending" | "applied" | "partially_applied" | "rejected" | "failed";
  scene: string;
  scene_label: string;
  summary: string;
  observations: string[];
  recommendations: AiRecommendation[];
  proposed_actions: AiAction[];
  /** 卡片顶部那句「将写入 WorkOS 3 条 · LifeOS 1 条」 */
  space_summary?: { life: number; work: number; unclear: number };
  applied_objects?: { kind: string; id: string; title: string; space: string; undone?: boolean }[];
  undone_at?: string | null;
  affected_items: string[];
  warnings: string[];
  facts?: Record<string, unknown>;
  meta?: {
    model?: string;
    latency_ms?: number;
    prompt_tokens?: number;
    completion_tokens?: number;
    context_summary?: Record<string, number | boolean>;
  };
  created_at?: string;
  decided_at?: string | null;
  conversation_id?: string;
  created_task_id?: string;
  audit?: { at: string; ok: number; total: number; results: unknown[] }[];
};

export type AiStatus = {
  available: boolean;
  message: string;
  enabled: boolean;
  configured: boolean;
  provider: string | null;
  model: string | null;
  base_url: string | null;
  scenes: { key: string; label: string }[];
  send_scope: { key: string; label: string; enabled: boolean }[];
};

export type AiContextPreview = {
  summary: { tasks: number; today_events: number; projects: number; rules: number; has_schedule: boolean };
  scope: { key: string; label: string; enabled: boolean }[];
  sample_titles: string[];
};

export type AiHistoryItem = {
  id: string;
  scene: string;
  scene_label: string;
  summary: string;
  status: string;
  action_count: number;
  created_at: string | null;
};

// ---------------- 项目 ----------------

export type ProjectStatus = "active" | "paused" | "completed" | "archived";

export type Milestone = {
  id: string;
  name: string;
  due_date: string | null;
  completed_at: string | null;
  is_done: boolean;
  is_overdue: boolean;
  days_left: number | null;
  task_total: number;
  task_done: number;
  percent: number;
  sort_order: number;
};

export type ProjectProgress = {
  task_total: number;
  task_done: number;
  percent: number;
  percent_by_time: number | null;
  done_minutes: number;
  total_minutes: number;
  by_status: Record<string, number>;
  has_tasks: boolean;
};

export type Project = {
  id: string;
  name: string;
  domain_id: string | null;
  domain_name: string | null;
  domain_color: string | null;
  description: string | null;
  goal: string | null;
  start_date: string | null;
  due_date: string | null;
  status: ProjectStatus;
  status_label: string;
  status_color: string;
  progress: ProjectProgress;
  percent: number;
  milestones: Milestone[];
  milestone_total: number;
  milestone_done: number;
  next_milestone: { id: string; name: string; due_date: string | null; days_left: number | null } | null;
  days_left: number | null;
  is_overdue: boolean;
  overdue_tasks: number;
  created_at: string;
  updated_at: string;
};

export type ProjectDetail = Project & {
  tasks: Task[];
  key_dates: { date: string; title: string; kind: "milestone" | "task"; is_done: boolean }[];
  weekly_load: { week_start: string; task_count: number; minutes: number }[];
};

// ---------------- 日历 ----------------

export type EventType = "work" | "study" | "family" | "life" | "rest" | "sleep" | "other";

export type CalendarEvent = {
  id: string;
  title: string;
  start: string;
  end: string;
  /** life / work / shared（作息模板这类两个空间共用的日常框架） */
  space: "life" | "work" | "shared";
  /** true = 另一个空间的安排，只有占用时间，没有任何详情 */
  masked?: boolean;
  event_type: EventType;
  event_type_label: string;
  color: string;
  is_fixed: boolean;
  buffer_minutes: number;
  note: string | null;
  task_id: string | null;
  task_title: string | null;
  domain_id: string | null;
  domain_name: string | null;
  domain_color: string | null;
  source: "manual" | "template" | "task" | "ai";
  source_label: string;
  duration_minutes: number;
  has_conflict: boolean;
  created_at: string;
};

export type CrossSpaceBusy = {
  space: "life" | "work";
  space_label: string;
  start: string;
  end: string;
  minutes: number;
  title: string;
};

export type CalendarConflict = {
  a_id: string;
  a_title: string;
  b_id: string;
  b_title: string;
  start: string;
  end: string;
  minutes: number;
  a_type: string;
  b_type: string;
};

export type DayLoad = {
  date: string;
  capacity_minutes: number;
  planned_minutes: number;
  free_minutes: number;
  ratio: number;
  is_workday: boolean;
  windows: { start: string; end: string; minutes: number }[];
};

export type UnscheduledTask = {
  id: string;
  title: string;
  status: TaskStatus;
  priority: Priority;
  quadrant: Quadrant | null;
  estimated_duration: number | null;
  due_date: string | null;
  domain_id: string | null;
  is_overdue: boolean;
};

export type DayView = {
  date: string;
  weekday: number;
  events: CalendarEvent[];
  conflicts: CalendarConflict[];
  load: DayLoad;
  unscheduled: UnscheduledTask[];
  max_core_tasks: number;
  planning: { load_ratio: number; buffer_minutes: number };
  is_overloaded: boolean;
};

export type WeekView = {
  start: string;
  end: string;
  events: CalendarEvent[];
  days: {
    date: string;
    weekday: number;
    load: DayLoad;
    event_count: number;
    task_count: number;
  }[];
  conflicts: CalendarConflict[];
  unscheduled: UnscheduledTask[];
  planning: { load_ratio: number; buffer_minutes: number };
};

export type MonthDay = {
  date: string;
  weekday: number;
  event_count: number;
  task_count: number;
  load: DayLoad;
  has_conflict: boolean;
  titles: { title: string; color: string }[];
};

export type MonthView = {
  year: number;
  month: number;
  days: MonthDay[];
  conflict_days: string[];
  planning: { load_ratio: number };
};

// ---------------- 批量迁移 ----------------

export type MigrationBucketItem = {
  task_id: string;
  title: string | null;
  space?: Space;
  reason?: string;
  event_count?: number;
};

export type MigrationConflict = {
  task_id: string;
  title: string;
  count: number;
  sample: { title: string; start: string; end: string };
};

export type MigrationPreview = {
  from_space: Space;
  to_space: Space;
  total: number;
  summary: { movable: number; skipped: number; need_fix: number; blocked: number };
  buckets: {
    movable: MigrationBucketItem[];
    skipped: MigrationBucketItem[];
    need_fix: MigrationBucketItem[];
    blocked: MigrationBucketItem[];
  };
  missing: { due_date: MigrationBucketItem[]; planned: MigrationBucketItem[] };
  conflicts: MigrationConflict[];
  can_run: boolean;
  event_count: number;
};

export type MigrationResult = {
  dry_run: boolean;
  batch_id?: string;
  from_space: Space;
  to_space: Space;
  total?: number;
  task_count?: number;
  moved: number;
  skipped: number;
  event_count: number;
  need_fix: MigrationBucketItem[];
  missing: { due_date: MigrationBucketItem[]; planned: MigrationBucketItem[] };
  conflicts: MigrationConflict[];
  message?: string;
};

export type MigrationBatch = {
  id: string;
  from_space: Space;
  to_space: Space;
  from_label: string;
  to_label: string;
  status: "success" | "failed" | "rolled_back";
  status_label: string;
  total: number;
  moved: number;
  skipped: number;
  failed: number;
  dry_run: boolean;
  message: string | null;
  created_at: string;
  rolled_back_at: string | null;
  items?: {
    task_id: string | null;
    title: string | null;
    from_space: Space | null;
    to_space: Space | null;
    status: string;
    reason: string | null;
    event_count: number;
  }[];
};
