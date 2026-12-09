import React, { useMemo, useRef, useState } from "react";
import type { CalendarEvent } from "../../lib/api";
import { HOUR_END, HOUR_START, hm, layoutDay, minutesToDate, snapTo } from "../../lib/calendar";
import { parseDate } from "../../lib/tasks";

const at = (value: string) => parseDate(value) || new Date(value);

export type TimelineProps = {
  day: Date;
  events: CalendarEvent[];
  hourHeight?: number;
  compact?: boolean;
  onDropTask?: (taskId: string, start: Date) => void;
  onDropEvent?: (eventId: string, start: Date) => void;
  onSelectEvent?: (ev: CalendarEvent) => void;
  onPickSlot?: (start: Date) => void;
  highlightId?: string | null;
  /** 周视图把时间刻度单独放在最左列，各天列内不再重复 */
  hideLabels?: boolean;
};

/**
 * 一天的竖向时间轴。事件块绝对定位，重叠时并排缩窄。
 * 拖拽协议：dataTransfer 里放 "task:<id>" 或 "event:<id>"，与任务侧栏/自身事件块约定一致。
 */
export default function TimelineColumn(props: TimelineProps) {
  const { day, events, hourHeight = 56, compact = false } = props;
  const contentRef = useRef<HTMLDivElement | null>(null);
  const [hoverMin, setHoverMin] = useState<number | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const positioned = useMemo(() => layoutDay(events, day), [events, day]);
  const totalHeight = (HOUR_END - HOUR_START) * hourHeight;
  const hours = useMemo(() => {
    const list: number[] = [];
    for (let h = HOUR_START; h <= HOUR_END; h += 1) list.push(h);
    return list;
  }, []);

  const minutesFromEvent = (clientY: number) => {
    const el = contentRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    const y = clientY - rect.top;
    const raw = (y / hourHeight) * 60 + HOUR_START * 60;
    return Math.max(HOUR_START * 60, Math.min(HOUR_END * 60 - 15, snapTo(raw)));
  };

  const isToday = (() => {
    const now = new Date();
    return (
      now.getFullYear() === day.getFullYear() &&
      now.getMonth() === day.getMonth() &&
      now.getDate() === day.getDate()
    );
  })();

  const nowTop = (() => {
    if (!isToday) return null;
    const now = new Date();
    const minutes = now.getHours() * 60 + now.getMinutes();
    if (minutes < HOUR_START * 60 || minutes > HOUR_END * 60) return null;
    return ((minutes - HOUR_START * 60) / 60) * hourHeight;
  })();

  return (
    <div className={"relative " + (compact ? "min-w-[132px]" : "")}>
      <div
        ref={contentRef}
        data-timeline
        className={"relative select-none " + (dragOver ? "bg-indigo-50/40" : "")}
        style={{ height: totalHeight }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
          const m = minutesFromEvent(e.clientY);
          setHoverMin(m);
        }}
        onDragLeave={() => {
          setDragOver(false);
          setHoverMin(null);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          const minutes = minutesFromEvent(e.clientY);
          setHoverMin(null);
          if (minutes === null) return;
          const start = minutesToDate(day, minutes);
          const raw = e.dataTransfer.getData("text/plain") || "";
          if (raw.indexOf("task:") === 0) props.onDropTask?.(raw.slice(5), start);
          else if (raw.indexOf("event:") === 0) props.onDropEvent?.(raw.slice(6), start);
        }}
        onClick={(e) => {
          if (!props.onPickSlot) return;
          const target = e.target as HTMLElement;
          if (target.closest("[data-event-block]")) return;
          const minutes = minutesFromEvent(e.clientY);
          if (minutes !== null) props.onPickSlot(minutesToDate(day, minutes));
        }}
      >
        {/* 小时刻度 */}
        {hours.map((h) => {
          const top = (h - HOUR_START) * hourHeight;
          const showLabel = !props.hideLabels && (compact ? h % 3 === 0 : h % 2 === 0);
          return (
            <div key={h} className="absolute left-0 right-0" style={{ top }}>
              <div className={"border-t " + (h === HOUR_START ? "border-slate-400" : "border-slate-300")} />
              {showLabel && h < HOUR_END && (
                <span
                  className={
                    "absolute -top-[7px] -left-10 w-9 text-right text-[11px] tabular-nums text-slate-600 bg-white pr-1 " +
                    (compact ? "hidden sm:block" : "")
                  }
                >
                  {h < 10 ? "0" + h : h}:00
                </span>
              )}
            </div>
          );
        })}

        {/* 拖拽落点提示 */}
        {hoverMin !== null && dragOver && (
          <div
            className="absolute left-0 right-0 border-t-2 border-dashed border-indigo-400 pointer-events-none"
            style={{ top: ((hoverMin - HOUR_START * 60) / 60) * hourHeight }}
          >
            <span className="absolute -top-5 left-1 text-[11px] font-medium text-indigo-600 bg-indigo-50 rounded px-1">
              {hm(minutesToDate(day, hoverMin))}
            </span>
          </div>
        )}

        {/* 事件块 */}
        {positioned.map((item) => {
          const ev = item.ev;
          const top = ((item.startMin - HOUR_START * 60) / 60) * hourHeight;
          const height = Math.max(18, ((item.endMin - item.startMin) / 60) * hourHeight - 2);
          const widthPct = 100 / item.cols;
          const leftPct = item.col * widthPct;
          const dim = item.endMin <= HOUR_START * 60 || item.startMin >= HOUR_END * 60;
          if (dim) return null;
          const isCompactHeight = height < 34;
          const isBg = !!item.background;
          // 另一个空间的安排：只画一条灰色斜纹，不显示任何详情，也不可拖动/点开
          const isMasked = !!ev.masked;
          return (
            <div
              key={ev.id}
              data-event-block
              draggable={!ev.is_fixed && !isMasked}
              onDragStart={(e) => {
                e.dataTransfer.setData("text/plain", "event:" + ev.id);
                e.dataTransfer.effectAllowed = "move";
              }}
              onClick={(e) => {
                e.stopPropagation();
                if (isMasked) return; // 另一空间的内容不可打开
                props.onSelectEvent?.(ev);
              }}
              title={
                isMasked
                  ? "另一空间已占用 " + hm(at(ev.start)) + "–" + hm(at(ev.end))
                  : ev.title + " · " + hm(at(ev.start)) + "–" + hm(at(ev.end))
              }
              className={
                "absolute rounded-md overflow-hidden cursor-pointer transition group " +
                (ev.is_fixed || isMasked ? "cursor-default " : "") +
                (isMasked ? "opacity-90 " : "") +
                (ev.has_conflict ? "ring-2 ring-rose-400 ring-offset-1 " : "hover:brightness-[0.97] ") +
                (props.highlightId === ev.id ? "ring-2 ring-indigo-600 " : "")
              }
              style={{
                top,
                height,
                left: isBg ? 0 : "calc(" + leftPct + "% + 2px)",
                width: isBg ? "100%" : "calc(" + widthPct + "% - 4px)",
                backgroundColor: isMasked
                  ? "#f4f4f4"
                  : isBg
                  ? ev.color + "14"
                  : ev.is_fixed
                  ? "#f4f4f4"
                  : "#ffffff",
                backgroundImage: isMasked
                  ? "repeating-linear-gradient(45deg, #c6c6c6 0 6px, transparent 6px 12px)"
                  : undefined,
                borderLeft: isBg || isMasked ? "none" : "3px solid " + ev.color,
                border: isMasked
                  ? "1px dashed #a9b1bc"
                  : isBg
                  ? undefined
                  : "1px solid " + ev.color,
              }}
            >
              <div className={"h-full " + (isBg ? "px-1.5 py-[2px]" : "px-1.5 py-[3px]")}>
                <div
                  className={
                    "leading-tight truncate " +
                    (isBg
                      ? "text-[11px] text-slate-600 font-normal"
                      : "text-[12px] font-medium " + (ev.is_fixed ? "text-slate-700" : "text-slate-900"))
                  }
                >
                  {ev.has_conflict && <span className="text-rose-500 mr-0.5">⚠</span>}
                  {isMasked ? (
                    <span className="text-slate-600 font-normal">该时间段已被占用</span>
                  ) : (
                    ev.title
                  )}
                </div>
                {!isCompactHeight && !isBg && !isMasked && (
                  <div className="text-[11px] text-slate-500 tabular-nums mt-[1px] truncate">
                    {hm(at(ev.start))}–{hm(at(ev.end))}
                    {ev.task_id ? " · 任务" : ""}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {/* 当前时间线 */}
        {nowTop !== null && (
          <div className="absolute left-0 right-0 pointer-events-none z-10" style={{ top: nowTop }}>
            <div className="relative border-t border-rose-400">
              <span className="absolute -left-1 -top-[3px] w-1.5 h-1.5 rounded-full bg-rose-500" />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
