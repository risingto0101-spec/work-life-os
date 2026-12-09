import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BatteryLow,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock,
  GripVertical,
  Plus,
  Sparkles,
  Wand2,
} from "lucide-react";
import {
  ApiError,
  CalendarConflict,
  CalendarEvent,
  DayView,
  Domain,
  MonthView,
  UnscheduledTask,
  WeekView,
  api,
} from "../lib/api";
import {
  HOUR_END,
  HOUR_START,
  WEEKDAY_FULL,
  addDays,
  dayKey,
  startOfDay,
  startOfWeek,
  weekDates,
} from "../lib/calendar";
import { PRIORITY_META, dateToLocalInput, formatDue, formatMinutes, parseDate, toLocalInput } from "../lib/tasks";
import { Card, PageHeader, Skeleton } from "../components/ui";
import TimelineColumn from "../components/calendar/TimelineColumn";
import EventDialog, { EventDraft } from "../components/calendar/EventDialog";
import Confirm from "../components/Confirm";
import { useToast } from "../components/Toast";

type ViewMode = "day" | "week" | "month";
const VIEW_KEY = "worklifeos.calendar.view";

export default function CalendarPage() {
  const toast = useToast();
  const qc = useQueryClient();
  const [view, setView] = useState<ViewMode>(() => {
    const saved = localStorage.getItem(VIEW_KEY);
    return saved === "week" || saved === "month" ? saved : "day";
  });
  const [anchor, setAnchor] = useState<Date>(() => startOfDay(new Date()));
  const [draft, setDraft] = useState<EventDraft | null>(null);
  const [conflict, setConflict] = useState<{
    message: string;
    conflicts: CalendarConflict[];
    retry: () => void;
  } | null>(null);
  const [templateAsk, setTemplateAsk] = useState(false);

  useEffect(() => {
    localStorage.setItem(VIEW_KEY, view);
  }, [view]);

  const dayQ = useQuery({
    queryKey: ["calendar", "day", dayKey(anchor)],
    queryFn: () => api.get<DayView>("/calendar/day?date=" + dayKey(anchor)),
    enabled: view === "day",
  });
  const weekQ = useQuery({
    queryKey: ["calendar", "week", dayKey(startOfWeek(anchor))],
    queryFn: () => api.get<WeekView>("/calendar/week?start=" + dayKey(startOfWeek(anchor))),
    enabled: view === "week",
  });
  const monthQ = useQuery({
    queryKey: ["calendar", "month", anchor.getFullYear(), anchor.getMonth() + 1],
    queryFn: () =>
      api.get<MonthView>(
        "/calendar/month?year=" + anchor.getFullYear() + "&month=" + (anchor.getMonth() + 1)
      ),
    enabled: view === "month",
  });
  const domainsQ = useQuery({ queryKey: ["domains"], queryFn: () => api.get<Domain[]>("/domains") });

  const refresh = useCallback(() => {
    qc.invalidateQueries({ queryKey: ["calendar"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["task-stats"] });
  }, [qc]);

  const handleError = (e: unknown, retry: () => void) => {
    const err = e as ApiError;
    if (err.code === 40901 && err.data?.conflicts) {
      setConflict({ message: err.message, conflicts: err.data.conflicts, retry });
      return;
    }
    toast.error(err.message || "操作失败");
  };

  const schedule = useMutation({
    mutationFn: (input: { taskId: string; start?: Date; autoDate?: string; force?: boolean }) =>
      api.post<{ ok: boolean; event: CalendarEvent; message?: string }>("/calendar/schedule-task", {
        task_id: input.taskId,
        start: input.start ? dateToLocalInput(input.start, true) : null,
        auto_date: input.autoDate || null,
        force: !!input.force,
      }),
    onSuccess: (data) => {
      if (data && data.ok === false) {
        toast.info((data as { message?: string }).message || "没有找到空档");
        return;
      }
      toast.success("已排入日历");
      refresh();
    },
    onError: (e, vars) => handleError(e, () => schedule.mutate({ ...vars, force: true })),
  });

  const moveEvent = useMutation({
    mutationFn: (input: { id: string; start: Date; durationMinutes: number; force?: boolean }) => {
      const end = new Date(input.start.getTime() + input.durationMinutes * 60000);
      return api.put("/calendar/events/" + input.id, {
        start: dateToLocalInput(input.start, true),
        end: dateToLocalInput(end, true),
        force: !!input.force,
      });
    },
    onSuccess: () => {
      toast.success("时间已调整");
      refresh();
    },
    onError: (e, vars) => handleError(e, () => moveEvent.mutate({ ...vars, force: true })),
  });

  const templating = useMutation({
    mutationFn: (overwrite: boolean) => {
      const startDay =
        view === "week"
          ? startOfWeek(anchor)
          : view === "month"
          ? new Date(anchor.getFullYear(), anchor.getMonth(), 1)
          : anchor;
      const endDay =
        view === "week"
          ? addDays(startOfWeek(anchor), 6)
          : view === "month"
          ? new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0)
          : anchor;
      return api.post<{ created: number; skipped: number; removed: number; message: string }>(
        "/calendar/template",
        { start_date: dayKey(startDay), end_date: dayKey(endDay), overwrite }
      );
    },
    onSuccess: (data) => {
      toast.success(data.message);
      setTemplateAsk(false);
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const shift = (dir: number) => {
    if (view === "day") setAnchor(addDays(anchor, dir));
    else if (view === "week") setAnchor(addDays(anchor, dir * 7));
    else setAnchor(new Date(anchor.getFullYear(), anchor.getMonth() + dir, 1));
  };

  const title = useMemo(() => {
    if (view === "day") {
      const wd = WEEKDAY_FULL[(anchor.getDay() + 6) % 7];
      return anchor.getFullYear() + " 年 " + (anchor.getMonth() + 1) + " 月 " + anchor.getDate() + " 日 · " + wd;
    }
    if (view === "week") {
      const s = startOfWeek(anchor);
      const e = addDays(s, 6);
      return s.getMonth() + 1 + " 月 " + s.getDate() + " 日 – " + (e.getMonth() + 1) + " 月 " + e.getDate() + " 日";
    }
    return anchor.getFullYear() + " 年 " + (anchor.getMonth() + 1) + " 月";
  }, [view, anchor]);

  // 注意：切到周视图后 dayQ 仍保留缓存（enabled=false 不会清数据），
  // 必须按当前视图取数据源，否则周视图会画出"周一的日程"。
  const allEvents = (view === "week" ? weekQ.data?.events : dayQ.data?.events) || [];

  const eventsForDay = (d: Date) => allEvents.filter((ev) => (ev.start || "").slice(0, 10) === dayKey(d));

  const openCreate = (start?: Date) => {
    const base = start || new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate(), 19, 30);
    const end = new Date(base.getTime() + 60 * 60000);
    setDraft({
      title: "",
      event_type: "study",
      start: dateToLocalInput(base),
      end: dateToLocalInput(end),
      note: "",
      buffer_minutes: 0,
      domain_id: null,
    });
  };

  const openEvent = (ev: CalendarEvent) => {
    setDraft({
      id: ev.id,
      title: ev.title,
      event_type: ev.event_type,
      start: toLocalInput(ev.start),
      end: toLocalInput(ev.end),
      note: ev.note || "",
      buffer_minutes: ev.buffer_minutes,
      domain_id: ev.domain_id,
      task_id: ev.task_id,
      task_title: ev.task_title,
      is_fixed: ev.is_fixed,
      source: ev.source,
    });
  };

  const dropTask = (taskId: string, start: Date) => schedule.mutate({ taskId, start });
  const dropEvent = (ev: CalendarEvent | undefined, start: Date) => {
    if (ev) moveEvent.mutate({ id: ev.id, start, durationMinutes: ev.duration_minutes });
  };
  const findEvent = (id: string) => allEvents.find((ev) => ev.id === id);

  const unscheduled: UnscheduledTask[] =
    (view === "week" ? weekQ.data?.unscheduled : dayQ.data?.unscheduled) || [];
  const load = dayQ.data?.load;
  const loadLimit = dayQ.data?.planning.load_ratio || 80;
  const conflicts = (view === "week" ? weekQ.data?.conflicts : dayQ.data?.conflicts) || [];
  const hasTemplate = allEvents.some((e) => e.source === "template");

  // 月视图必须按"周一开头"补齐月初空格，否则 1 号会画到错误的星期下面
  const monthCells: (MonthView["days"][number] | null)[] = (() => {
    const days = monthQ.data?.days || [];
    if (!days.length) return [];
    const first = parseDate(days[0].date) as Date;
    const lead = (first.getDay() + 6) % 7;
    const cells: (MonthView["days"][number] | null)[] = [];
    for (let i = 0; i < lead; i += 1) cells.push(null);
    days.forEach((d) => cells.push(d));
    while (cells.length % 7 !== 0) cells.push(null);
    return cells;
  })();

  return (
    <div className="animate-in">
      <PageHeader
        title="日历"
        description="把任务放进具体时间段，才算真的会做。固定作息自动铺底，冲突不会被悄悄覆盖。"
        actions={
          <>
            <button className="btn-ghost h-8" onClick={() => setTemplateAsk(true)}>
              <Wand2 size={14} /> 铺作息模板
            </button>
            <button className="btn-primary h-8" onClick={() => openCreate()}>
              <Plus size={14} /> 新建日程
            </button>
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-2 mb-3">
        <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
          {(["day", "week", "month"] as ViewMode[]).map((v) => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={
                "h-7 px-3 rounded-md text-[12px] font-medium transition " +
                (view === v ? "bg-white text-slate-800 shadow-sm" : "text-slate-700 hover:text-slate-900")
              }
            >
              {v === "day" ? "日" : v === "week" ? "周" : "月"}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => shift(-1)}
            className="w-7 h-7 rounded-lg hover:bg-slate-100 flex items-center justify-center text-slate-500"
          >
            <ChevronLeft size={16} />
          </button>
          <button onClick={() => setAnchor(startOfDay(new Date()))} className="btn-ghost h-7 text-[12px]">
            今天
          </button>
          <button
            onClick={() => shift(1)}
            className="w-7 h-7 rounded-lg hover:bg-slate-100 flex items-center justify-center text-slate-500"
          >
            <ChevronRight size={16} />
          </button>
        </div>
        <div className="text-[14px] font-medium text-slate-800">{title}</div>
        <div className="flex-1" />
        <div className="hidden sm:flex items-center gap-3 text-[11px] text-slate-500">
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-sm bg-slate-300" /> 固定作息
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-sm bg-indigo-400" /> 任务/安排
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-sm bg-rose-400" /> 冲突
          </span>
        </div>
      </div>

      {conflicts.length > 0 && (
        <div className="mb-3 rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2.5 flex items-start gap-2">
          <AlertTriangle size={15} className="text-rose-500 mt-0.5 shrink-0" />
          <div className="text-[13px] text-rose-700 leading-relaxed">
            发现 {conflicts.length} 处时间重叠，已在日历上标红。
            <span className="text-rose-500/90">
              {" "}
              {conflicts
                .slice(0, 3)
                .map((c) => c.a_title + " ↔ " + c.b_title + "（" + c.minutes + " 分钟）")
                .join("；")}
            </span>
          </div>
        </div>
      )}

      {view === "day" && (
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_268px] gap-3.5">
          <Card pad={false} className="overflow-hidden">
            <div className="px-4 py-2.5 border-b border-[#e0e0e0] flex items-center gap-2 whitespace-nowrap overflow-hidden">
              <CalendarDays size={14} className="text-slate-500 shrink-0" />
              <span className="text-[13px] font-medium text-slate-700 hidden sm:inline">{title}</span>
              <span className="text-[12px] font-medium text-slate-700 sm:hidden">今日安排</span>
              {load && (
                <span className="text-[12px] text-slate-500 ml-1 hidden md:inline">
                  可安排 {formatMinutes(load.capacity_minutes)}
                </span>
              )}
              <div className="flex-1" />
              {load && load.planned_minutes > 0 && (
                <span
                  className={
                    "text-[12px] tabular-nums " +
                    (load.ratio > loadLimit ? "text-rose-600 font-medium" : "text-slate-500")
                  }
                >
                  已排 {formatMinutes(load.planned_minutes)} · {load.ratio}%
                </span>
              )}
            </div>

            <div className="overflow-y-auto max-h-[calc(100vh-300px)] min-h-[400px]">
              {dayQ.isLoading ? (
                <div className="p-4 space-y-2">
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                </div>
              ) : (
                <div className="pl-11 pr-2 py-1">
                  <TimelineColumn
                    day={anchor}
                    events={eventsForDay(anchor)}
                    onDropTask={dropTask}
                    onDropEvent={(id, start) => dropEvent(findEvent(id), start)}
                    onSelectEvent={openEvent}
                    onPickSlot={(start) => openCreate(start)}
                  />
                </div>
              )}
            </div>
          </Card>

          <div className="space-y-3.5">
            {load && <LoadCard load={load} limit={loadLimit} />}
            <UnscheduledPanel
              tasks={unscheduled}
              onAutoPlace={(id) => schedule.mutate({ taskId: id, autoDate: dayKey(anchor) })}
            />
          </div>
        </div>
      )}

      {view === "week" && (
        <div className="space-y-3.5">
          <Card pad={false} className="overflow-hidden">
            <div className="overflow-x-auto">
              <div className="min-w-[820px]">
                <div className="grid grid-cols-[52px_repeat(7,1fr)] border-b border-[#e0e0e0]">
                  <div />
                  {weekDates(anchor).map((d) => {
                    const brief = weekQ.data?.days.find((x) => x.date === dayKey(d));
                    const isToday = dayKey(d) === dayKey(new Date());
                    return (
                      <button
                        key={dayKey(d)}
                        onClick={() => {
                          setAnchor(startOfDay(d));
                          setView("day");
                        }}
                        className={
                          "py-2 px-1 text-center border-l border-[#e0e0e0] hover:bg-slate-50 " +
                          (isToday ? "bg-indigo-50/50" : "")
                        }
                      >
                        <div className="text-[11px] text-slate-500">
                          {WEEKDAY_FULL[(d.getDay() + 6) % 7]}
                        </div>
                        <div
                          className={
                            "text-[13px] font-semibold " + (isToday ? "text-indigo-600" : "text-slate-700")
                          }
                        >
                          {d.getDate()}
                        </div>
                        <div className="text-[11px] text-slate-500 tabular-nums mt-0.5">
                          {brief && brief.event_count > 0 ? brief.event_count + " 项" : "—"}
                          {brief && brief.load.ratio > (weekQ.data?.planning.load_ratio || 80) ? " ⚠" : ""}
                        </div>
                      </button>
                    );
                  })}
                </div>
                <div className="grid grid-cols-[52px_repeat(7,1fr)]">
                  <div className="relative">
                    {Array.from({ length: HOUR_END - HOUR_START }).map((_, i) =>
                      (HOUR_START + i) % 2 === 0 ? (
                        <div
                          key={i}
                          className="absolute right-1.5 text-[11px] text-slate-500 tabular-nums -translate-y-1/2"
                          style={{ top: i * 44 }}
                        >
                          {String(HOUR_START + i).padStart(2, "0")}:00
                        </div>
                      ) : null
                    )}
                    <div style={{ height: (HOUR_END - HOUR_START) * 44 }} />
                  </div>
                  {weekDates(anchor).map((d) => (
                    <div key={dayKey(d)} className="border-l border-[#e0e0e0]">
                      <TimelineColumn
                        day={d}
                        events={eventsForDay(d)}
                        hourHeight={44}
                        compact
                        hideLabels
                        onDropTask={dropTask}
                        onDropEvent={(id, start) => dropEvent(findEvent(id), start)}
                        onSelectEvent={openEvent}
                        onPickSlot={(start) => openCreate(start)}
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </Card>
          <div className="grid sm:grid-cols-2 gap-3.5">
            <UnscheduledPanel
              tasks={unscheduled}
              onAutoPlace={(id) => schedule.mutate({ taskId: id, autoDate: dayKey(anchor) })}
            />
            <Card>
              <div className="text-[13px] font-medium text-slate-700 mb-2">本周负荷</div>
              <div className="space-y-1.5">
                {(weekQ.data?.days || []).map((d) => (
                  <div key={d.date} className="flex items-center gap-2">
                    <span className="text-[12px] text-slate-500 w-10">{WEEKDAY_FULL[d.weekday]}</span>
                    <div className="flex-1 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className={
                          "h-full rounded-full " +
                          (d.load.ratio > (weekQ.data?.planning.load_ratio || 80) ? "bg-rose-500" : "bg-indigo-400")
                        }
                        style={{ width: Math.min(d.load.ratio, 100) + "%" }}
                      />
                    </div>
                    <span className="text-[11px] text-slate-500 tabular-nums w-16 text-right">
                      {formatMinutes(d.load.planned_minutes) || "0 分"}
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}

      {view === "month" && (
        <Card pad={false} className="overflow-hidden">
          <div className="grid grid-cols-7 border-b border-[#e0e0e0] bg-slate-50/60">
            {WEEKDAY_FULL.map((w) => (
              <div key={w} className="py-1.5 text-center text-[12px] text-slate-500">
                {w}
              </div>
            ))}
          </div>
          <div className="grid grid-cols-7">
            {monthCells.map((d, cellIndex) => {
              if (!d) {
                return (
                  <div
                    key={"pad-" + cellIndex}
                    className="h-[96px] border-b border-r border-[#e0e0e0] bg-slate-50/40"
                  />
                );
              }
              const date = parseDate(d.date) as Date;
              const inMonth = date.getMonth() + 1 === anchor.getMonth() + 1;
              const isToday = d.date === dayKey(new Date());
              const over = d.load.ratio > (monthQ.data?.planning.load_ratio || 80);
              return (
                <div
                  key={d.date}
                  role="button"
                  tabIndex={0}
                  onClick={() => {
                    setAnchor(startOfDay(date));
                    setView("day");
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      setAnchor(startOfDay(date));
                      setView("day");
                    }
                  }}
                  className={
                    "h-[96px] border-b border-r border-[#e0e0e0] px-1.5 pt-1.5 pb-1 flex flex-col overflow-hidden cursor-pointer transition hover:bg-slate-50 " +
                    (inMonth ? "" : "bg-slate-50/40 ") +
                    (d.has_conflict ? "bg-rose-50/50 " : "")
                  }
                >
                  <div className="flex items-center gap-1 shrink-0">
                    <span
                      className={
                        "text-[11px] tabular-nums w-[18px] h-[18px] flex items-center justify-center rounded-full " +
                        (isToday
                          ? "bg-indigo-600 text-white font-semibold"
                          : inMonth
                          ? "text-slate-600"
                          : "text-slate-500")
                      }
                    >
                      {date.getDate()}
                    </span>
                    {d.has_conflict && <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />}
                    <div className="flex-1" />
                    {d.event_count > 0 && (
                      <span className={"text-[11px] tabular-nums " + (over ? "text-rose-500" : "text-slate-500")}>
                        {d.event_count} 项
                      </span>
                    )}
                  </div>
                  <div className="mt-1 space-y-[2px] overflow-hidden">
                    {d.titles.slice(0, 2).map((t, i) => (
                      <div key={i} className="flex items-center gap-1">
                        <span className="w-1 h-1 rounded-full shrink-0" style={{ backgroundColor: t.color }} />
                        <span className="text-[11px] text-slate-600 truncate leading-[13px]">{t.title}</span>
                      </div>
                    ))}
                    {d.event_count > 2 && (
                      <div className="text-[11px] text-slate-500 pl-2 leading-[13px]">+{d.event_count - 2} 项</div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <EventDialog
        draft={draft}
        domains={domainsQ.data || []}
        onClose={() => setDraft(null)}
        onSaved={() => {
          setDraft(null);
          refresh();
        }}
      />

      <Confirm
        open={!!conflict}
        tone="danger"
        title="时间上有重叠"
        description={conflict?.message || ""}
        items={(conflict?.conflicts || []).map((c) => {
          const other = c.a_id === "__new__" ? c.b_title : c.a_title;
          return other + " · 重叠 " + c.minutes + " 分钟";
        })}
        confirmText="仍然安排"
        onCancel={() => setConflict(null)}
        onConfirm={() => {
          if (!conflict) return;
          const retry = conflict.retry;
          setConflict(null);
          retry();
        }}
      />

      <Confirm
        open={templateAsk}
        title={hasTemplate ? "重新铺设作息模板？" : "铺设作息模板"}
        description={
          hasTemplate
            ? "当前范围已有模板块，重新铺设会先删掉旧的固定块（你自己加的日程和任务排期不受影响）。"
            : "会按设置页里的作息时间，把上班、午休、晚餐、洗漱等固定时间铺进日历。这些块不可拖动，改时间请去设置页。"
        }
        confirmText={hasTemplate ? "替换旧模板" : "开始铺设"}
        onCancel={() => setTemplateAsk(false)}
        loading={templating.isPending}
        onConfirm={() => templating.mutate(hasTemplate)}
      />
    </div>
  );
}

function LoadCard(props: { load: DayView["load"]; limit: number }) {
  const ratio = Math.min(props.load.ratio, 100);
  const over = props.load.ratio > props.limit;
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-medium text-slate-700">今日负荷</span>
        {over ? (
          <span className="badge bg-rose-50 text-rose-600">
            <BatteryLow size={11} /> 计划过载
          </span>
        ) : (
          <span className="text-[11px] text-slate-500">弹性 {100 - ratio}%</span>
        )}
      </div>
      <div className="mt-2 h-2 rounded-full bg-slate-100 overflow-hidden">
        <div
          className={"h-full rounded-full transition-all " + (over ? "bg-rose-500" : "bg-indigo-500")}
          style={{ width: ratio + "%" }}
        />
      </div>
      <div className="mt-2 flex items-baseline justify-between text-[12px]">
        <span className="text-slate-500">
          已排{" "}
          <span className="text-slate-700 font-medium tabular-nums">
            {formatMinutes(props.load.planned_minutes) || "0 分"}
          </span>
        </span>
        <span className="text-slate-500">
          可安排 <span className="tabular-nums">{formatMinutes(props.load.capacity_minutes)}</span>
        </span>
      </div>
      <div className="mt-1.5 text-[11px] text-slate-500 leading-relaxed">
        {over
          ? "排超过了你设定的 " + props.limit + "%，建议挪走一两件或缩短时长。"
          : props.load.ratio === 0
          ? "还没排具体时间。从下面把任务拖到时间轴上即可。"
          : "还剩 " + formatMinutes(props.load.free_minutes) + " 弹性时间，留给突发事。"}
      </div>
    </Card>
  );
}

function UnscheduledPanel(props: { tasks: UnscheduledTask[]; onAutoPlace: (id: string) => void }) {
  const [q, setQ] = useState("");
  const list = props.tasks.filter((t) => !q || t.title.indexOf(q) >= 0);
  return (
    <Card pad={false} className="overflow-hidden">
      <div className="px-3.5 py-2.5 border-b border-[#e0e0e0]">
        <div className="flex items-center gap-1.5">
          <Clock size={13} className="text-slate-500" />
          <span className="text-[13px] font-medium text-slate-700">待安排</span>
          <span className="text-[11px] text-slate-500">{props.tasks.length}</span>
          <div className="flex-1" />
          <span className="text-[11px] text-slate-500 hidden sm:inline">拖进时间轴</span>
        </div>
        <input
          className="input-sm mt-2"
          placeholder="搜任务…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>
      <div className="max-h-[380px] overflow-y-auto">
        {list.length === 0 ? (
          <div className="px-3.5 py-6 text-center text-[12px] text-slate-500 leading-relaxed">
            没有待安排的任务。
            <br />
            要么都排好了，要么去任务页记几件。
          </div>
        ) : (
          list.map((t) => (
            <div
              key={t.id}
              draggable
              onDragStart={(e) => {
                e.dataTransfer.setData("text/plain", "task:" + t.id);
                e.dataTransfer.effectAllowed = "copy";
              }}
              className="group px-3 py-2 border-b border-[#e0e0e0] last:border-0 hover:bg-slate-50/80 cursor-grab active:cursor-grabbing"
            >
              <div className="flex items-start gap-1.5">
                <GripVertical size={13} className="text-slate-500 mt-0.5 shrink-0 group-hover:text-slate-500" />
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] text-slate-700 leading-snug line-clamp-2">{t.title}</div>
                  <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-500">
                    <span className={"px-1 rounded border " + (PRIORITY_META[t.priority]?.chip || "")}>
                      {t.priority}
                    </span>
                    {t.estimated_duration ? <span>{formatMinutes(t.estimated_duration)}</span> : <span>未估时</span>}
                    {t.due_date && (
                      <span className={t.is_overdue ? "text-rose-500" : ""}>{formatDue(t.due_date, false)}</span>
                    )}
                  </div>
                </div>
                <button
                  onClick={() => props.onAutoPlace(t.id)}
                  title="自动放进当天第一个足够长的空档"
                  className="opacity-0 group-hover:opacity-100 w-6 h-6 rounded-md hover:bg-indigo-50 text-indigo-500 flex items-center justify-center shrink-0"
                >
                  <Sparkles size={12} />
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </Card>
  );
}
