import type { CalendarConflict, CalendarEvent } from "./api";
import { parseDate } from "./tasks";

export const HOUR_START = 6;
export const HOUR_END = 24;
export const SNAP_MINUTES = 15;

export const EVENT_TYPE_OPTIONS: { value: string; label: string; color: string }[] = [
  { value: "work", label: "工作", color: "#0f62fe" },
  { value: "study", label: "学习", color: "#262626" },
  { value: "family", label: "家庭", color: "#8b4239" },
  { value: "life", label: "生活事务", color: "#9a7a3b" },
  { value: "rest", label: "休息", color: "#507a67" },
  { value: "sleep", label: "睡眠", color: "#6f6f6f" },
  { value: "other", label: "其他", color: "#8d8d8d" },
];

export const WEEKDAY_SHORT = ["一", "二", "三", "四", "五", "六", "日"];
export const WEEKDAY_FULL = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];

function pad(n: number) {
  return n < 10 ? "0" + n : "" + n;
}

export function hm(d: Date) {
  return pad(d.getHours()) + ":" + pad(d.getMinutes());
}

export function dayKey(d: Date) {
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
}

export function startOfDay(d: Date) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

export function addDays(d: Date, n: number) {
  const out = new Date(d.getTime());
  out.setDate(out.getDate() + n);
  return out;
}

/** 周一为一周起点 */
export function startOfWeek(d: Date) {
  const base = startOfDay(d);
  const delta = (base.getDay() + 6) % 7;
  return addDays(base, -delta);
}

export function weekDates(anchor: Date) {
  const start = startOfWeek(anchor);
  return Array.from({ length: 7 }, (_, i) => addDays(start, i));
}

/** 月视图 6×7 网格（含前后月补白） */
export function monthMatrix(year: number, month: number) {
  const first = new Date(year, month - 1, 1);
  const gridStart = startOfWeek(first);
  return Array.from({ length: 42 }, (_, i) => addDays(gridStart, i));
}

export type Positioned = {
  ev: CalendarEvent;
  startMin: number;
  endMin: number;
  col: number;
  cols: number;
  /** 背景层：作息模板里的「工作」容器块铺满整行，任务块叠在上面 */
  background?: boolean;
};

/**
 * 计算一天内事件的位置与"并排列数"。
 * 重叠的事件会缩小宽度并排显示，避免互相盖住（这也是冲突的可视化前提）。
 */
export function layoutDay(events: CalendarEvent[], day: Date): Positioned[] {
  const dayStart = startOfDay(day);
  const baseMs = dayStart.getTime();

  const items = events
    .map((ev) => {
      const s = parseDate(ev.start);
      const e = parseDate(ev.end);
      if (!s || !e) return null;
      const startMin = Math.round((s.getTime() - baseMs) / 60000);
      const endMin = Math.max(startMin + 10, Math.round((e.getTime() - baseMs) / 60000));
      return { ev, startMin, endMin, col: 0, cols: 1 };
    })
    .filter(Boolean) as Positioned[];

  items.sort((a, b) => a.startMin - b.startMin || a.endMin - b.endMin);

  // 「工作」容器块只是时间背景，不参与并排分列，否则会把任务块挤成半宽
  const containers = items.filter((i) => i.ev.is_fixed && i.ev.event_type === "work");
  const normals = items.filter((i) => !(i.ev.is_fixed && i.ev.event_type === "work"));
  containers.forEach((item) => {
    item.col = 0;
    item.cols = 1;
    item.background = true;
  });

  items.length = 0;
  items.push(...normals);

  let cluster: Positioned[] = [];
  let clusterEnd = -1;

  const flush = () => {
    if (!cluster.length) return;
    // 贪心分列：每列记录已占用到第几分钟
    const colEnds: number[] = [];
    cluster.forEach((item) => {
      let col = colEnds.findIndex((end) => end <= item.startMin);
      if (col === -1) {
        colEnds.push(item.endMin);
        col = colEnds.length - 1;
      } else {
        colEnds[col] = item.endMin;
      }
      item.col = col;
    });
    const cols = Math.max(colEnds.length, 1);
    cluster.forEach((item) => (item.cols = cols));
    cluster = [];
    clusterEnd = -1;
  };

  items.forEach((item) => {
    if (cluster.length && item.startMin >= clusterEnd) flush();
    cluster.push(item);
    clusterEnd = Math.max(clusterEnd, item.endMin);
  });
  flush();

  // 背景块排在前面，DOM 顺序保证它绘制在其他块之下
  return containers.concat(items);
}

export function conflictIds(conflicts: CalendarConflict[]): Set<string> {
  const out = new Set<string>();
  conflicts.forEach((c) => {
    out.add(c.a_id);
    out.add(c.b_id);
  });
  return out;
}

export function snapTo(minutes: number, step = SNAP_MINUTES) {
  return Math.max(0, Math.round(minutes / step) * step);
}

/** "HH:mm" 或分钟数 -> 当天的时间点 */
export function minutesToDate(day: Date, minutes: number) {
  const out = startOfDay(day);
  out.setMinutes(minutes);
  return out;
}

export function loadTone(ratio: number, limit: number) {
  if (ratio > limit) return { bar: "bg-rose-500", text: "text-rose-600", label: "计划过载" };
  if (ratio > 0) return { bar: "bg-indigo-500", text: "text-slate-600", label: "已排计划" };
  return { bar: "bg-emerald-500", text: "text-slate-500", label: "还没安排" };
}
