import type { Task, TaskStatus, Quadrant } from "./api";

// ---------------- 状态与优先级元信息 ----------------

export const STATUS_META: Record<
  TaskStatus,
  { label: string; dot: string; bar: string; chip: string; hint: string }
> = {
  inbox: {
    label: "待整理",
    dot: "bg-amber-400",
    bar: "bg-amber-300",
    chip: "bg-amber-50 text-amber-700",
    hint: "先记下来，之后再决定什么时候做",
  },
  todo: {
    label: "待处理",
    dot: "bg-slate-400",
    bar: "bg-slate-300",
    chip: "bg-slate-100 text-slate-600",
    hint: "已明确要做，还没开始",
  },
  in_progress: {
    label: "进行中",
    dot: "bg-indigo-500",
    bar: "bg-indigo-400",
    chip: "bg-indigo-50 text-indigo-700",
    hint: "正在做的事",
  },
  deferred: {
    label: "已延期",
    dot: "bg-rose-400",
    bar: "bg-rose-300",
    chip: "bg-rose-50 text-rose-600",
    hint: "被推迟了，需要重新安排",
  },
  done: {
    label: "已完成",
    dot: "bg-emerald-500",
    bar: "bg-emerald-300",
    chip: "bg-emerald-50 text-emerald-700",
    hint: "已经做完",
  },
  cancelled: {
    label: "已取消",
    dot: "bg-slate-300",
    bar: "bg-slate-200",
    chip: "bg-slate-100 text-slate-500",
    hint: "决定不做了",
  },
};

export const STATUS_ORDER: TaskStatus[] = ["inbox", "todo", "in_progress", "deferred", "done", "cancelled"];

export const BOARD_COLUMNS: TaskStatus[] = ["inbox", "todo", "in_progress", "deferred", "done"];

/** 与后端 TRANSITIONS 保持一致，仅用于前端禁用非法拖拽目标 */
export const TRANSITIONS: Record<TaskStatus, TaskStatus[]> = {
  inbox: ["todo", "in_progress", "done", "deferred", "cancelled"],
  todo: ["inbox", "in_progress", "done", "deferred", "cancelled"],
  in_progress: ["todo", "done", "deferred", "cancelled"],
  deferred: ["todo", "in_progress", "done", "cancelled"],
  done: ["todo", "in_progress"],
  cancelled: ["todo"],
};

export function canTransition(from: TaskStatus, to: TaskStatus) {
  return from === to || (TRANSITIONS[from] || []).indexOf(to) >= 0;
}

export const PRIORITY_META: Record<string, { label: string; chip: string; text: string }> = {
  P0: { label: "P0", chip: "bg-rose-50 text-rose-600 border-rose-100", text: "text-rose-600" },
  P1: { label: "P1", chip: "bg-amber-50 text-amber-700 border-amber-100", text: "text-amber-600" },
  P2: { label: "P2", chip: "bg-slate-50 text-slate-500 border-slate-300", text: "text-slate-500" },
  P3: { label: "P3", chip: "bg-slate-50 text-slate-500 border-slate-300", text: "text-slate-500" },
};

export const QUADRANT_META: Record<
  Quadrant,
  { label: string; short: string; desc: string; accent: string; soft: string }
> = {
  q1: {
    label: "重要且紧急",
    short: "立刻做",
    desc: "今天的火烧眉毛，先处理",
    accent: "#8b4239",
    soft: "rgba(139,66,57,0.06)",
  },
  q2: {
    label: "重要不紧急",
    short: "安排做",
    desc: "长期价值最高，要主动排时间",
    accent: "#0f62fe",
    soft: "rgba(75,65,181,0.06)",
  },
  q3: {
    label: "紧急不重要",
    short: "快速处理",
    desc: "尽快扫掉，别占太多精力",
    accent: "#9a7a3b",
    soft: "rgba(154,122,59,0.08)",
  },
  q4: {
    label: "不重要不紧急",
    short: "可以考虑不做",
    desc: "想清楚是否值得占用时间",
    accent: "#6f6f6f",
    soft: "rgba(100,108,120,0.07)",
  },
};

// ---------------- 时间显示 ----------------

const WEEK_CN = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

function pad(n: number) {
  return n < 10 ? "0" + n : "" + n;
}

export function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  // 后端返回 "2026-12-01T18:00:00"，直接 new Date 在部分旧浏览器里按 UTC 解析，
  // 这里手动拆解，保证按本地时间理解。
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/.exec(value);
  if (!m) {
    const d = new Date(value);
    return isNaN(d.getTime()) ? null : d;
  }
  return new Date(
    Number(m[1]),
    Number(m[2]) - 1,
    Number(m[3]),
    m[4] ? Number(m[4]) : 0,
    m[5] ? Number(m[5]) : 0,
    m[6] ? Number(m[6]) : 0
  );
}

export function toLocalInput(value: string | null | undefined): string {
  const d = parseDate(value);
  if (!d) return "";
  return (
    d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes())
  );
}

/** Date -> "YYYY-MM-DDTHH:mm:ss"（本地时间，不带时区，和后端存储格式一致） */
export function dateToLocalInput(d: Date, withSeconds = false): string {
  const base =
    d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
  return withSeconds ? base + ":" + pad(d.getSeconds()) : base;
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  return value.length === 16 ? value + ":00" : value;
}

export function isSameDay(a: Date, b: Date) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** 人性化截止时间：逾期 2 天 / 今天 18:00 / 明天 / 周三 / 12月3日 */
export function formatDue(value: string | null | undefined, withTime = true): string {
  const d = parseDate(value);
  if (!d) return "";
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const dayDiff = Math.floor((new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() - startOfToday.getTime()) / 86400000);
  const time = withTime && (d.getHours() || d.getMinutes()) ? " " + pad(d.getHours()) + ":" + pad(d.getMinutes()) : "";

  if (dayDiff < 0) return "逾期 " + -dayDiff + " 天";
  if (dayDiff === 0) return "今天" + time;
  if (dayDiff === 1) return "明天" + time;
  if (dayDiff === 2) return "后天" + time;
  if (dayDiff < 7) {
    const delta = (d.getDay() - now.getDay() + 7) % 7;
    return (delta === 0 ? "下" : "") + WEEK_CN[d.getDay()] + time;
  }
  return d.getMonth() + 1 + "月" + d.getDate() + "日" + time;
}

export function formatStamp(value: string | null | undefined): string {
  const d = parseDate(value);
  if (!d) return "";
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
}

export function dueTone(task: Task): string {
  if (task.is_overdue) return "text-rose-600";
  if (task.due_bucket === "today") return "text-amber-600";
  if (task.due_bucket === "tomorrow") return "text-slate-600";
  return "text-slate-500";
}

/** 分钟 -> 1 小时 20 分 */
export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return "";
  if (minutes < 60) return minutes + " 分";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? h + " 小时 " + m + " 分" : h + " 小时";
}

// ---------------- 列表分组 ----------------

export const BUCKET_ORDER = ["overdue", "today", "tomorrow", "this_week", "later", "none"] as const;

export const BUCKET_LABEL: Record<string, string> = {
  overdue: "已逾期",
  today: "今天",
  tomorrow: "明天",
  this_week: "本周内",
  later: "以后",
  none: "没有截止时间",
};

const STATUS_RANK: Record<string, number> = { in_progress: 0, todo: 1, inbox: 2, deferred: 3, done: 4, cancelled: 5 };
const PRIORITY_RANK: Record<string, number> = { P0: 0, P1: 1, P2: 2, P3: 3 };

export function groupByBucket(tasks: Task[]) {
  const groups: { key: string; label: string; items: Task[] }[] = [];
  BUCKET_ORDER.forEach((key) => {
    const items = tasks.filter((t) => (t.due_bucket || "none") === key);
    if (!items.length) return;
    items.sort((a, b) => {
      const s = (STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9);
      if (s !== 0) return s;
      const p = (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9);
      if (p !== 0) return p;
      return (a.due_date || "").localeCompare(b.due_date || "");
    });
    groups.push({ key, label: BUCKET_LABEL[key] || key, items });
  });
  return groups;
}

export function sortByUpdated(tasks: Task[]) {
  return tasks.slice().sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || ""));
}
