import React from "react";
import { AlarmClock, Check, CheckSquare, Clock3, ListTree, RotateCcw, Play, GripVertical } from "lucide-react";
import type { Task } from "../../lib/api";
import { PRIORITY_META, STATUS_META, dueTone, formatDue, formatMinutes } from "../../lib/tasks";

export function PriorityChip({ priority }: { priority: string }) {
  const meta = PRIORITY_META[priority] || PRIORITY_META.P2;
  return (
    <span className={"inline-flex items-center h-[19px] px-1.5 rounded-md border text-[11px] font-semibold tracking-wide " + meta.chip}>
      {meta.label}
    </span>
  );
}

export function DomainTag(props: { name: string | null; color: string | null }) {
  if (!props.name) return null;
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap">
      <span className="w-[7px] h-[7px] rounded-full shrink-0" style={{ background: props.color || "#8d8d8d" }} />
      {props.name}
    </span>
  );
}

export function DueText(props: { task: Task }) {
  if (!props.task.due_date) return null;
  return (
    <span className={"inline-flex items-center gap-1 whitespace-nowrap tabular-nums " + dueTone(props.task)}>
      <Clock3 size={11} />
      {formatDue(props.task.due_date)}
    </span>
  );
}

export function SubtaskProgress(props: { task: Task }) {
  if (!props.task.subtask_total) return null;
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap tabular-nums">
      <ListTree size={11} />
      {props.task.subtask_done}/{props.task.subtask_total}
    </span>
  );
}

export function DeferMark(props: { task: Task }) {
  if (!props.task.defer_count) return null;
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap text-rose-500">
      <AlarmClock size={11} />
      延期 {props.task.defer_count} 次
    </span>
  );
}

/** 列表视图的一行 */
export function TaskRow(props: {
  task: Task;
  onOpen: () => void;
  onToggleDone: () => void;
  onStart: () => void;
  onReopen: () => void;
  busy?: boolean;
  selectable?: boolean;
  selected?: boolean;
  onSelect?: () => void;
}) {
  const { task } = props;
  const meta = STATUS_META[task.status];
  const finished = task.status === "done" || task.status === "cancelled";

  return (
    <div
      onClick={props.selectable ? props.onSelect : props.onOpen}
      className={
        "group flex items-start gap-3 px-3 py-2.5 rounded-xl cursor-pointer transition " +
        (props.selected ? "bg-indigo-50/70 ring-1 ring-indigo-300" : "hover:bg-slate-50/90")
      }
    >
      {props.selectable ? (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            props.onSelect?.();
          }}
          title={props.selected ? "取消选择" : "选中"}
          className={
            "mt-[1px] w-[18px] h-[18px] shrink-0 rounded-[5px] border flex items-center justify-center transition " +
            (props.selected
              ? "bg-indigo-600 border-indigo-600 text-white"
              : "border-slate-300 text-transparent hover:border-indigo-500")
          }
        >
          {props.selected ? <Check size={12} strokeWidth={3} /> : null}
        </button>
      ) : (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            finished ? props.onReopen() : props.onToggleDone();
          }}
          title={finished ? "重新打开" : "标记完成"}
          className={
            "mt-[1px] w-[18px] h-[18px] shrink-0 rounded-full border flex items-center justify-center transition " +
            (task.status === "done"
              ? "bg-emerald-500 border-emerald-500 text-white"
              : "border-slate-300 text-transparent hover:border-emerald-500 hover:text-emerald-500")
          }
        >
          {task.status === "done" ? <Check size={12} strokeWidth={3} /> : <Check size={11} strokeWidth={3} />}
        </button>
      )}

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span
            className={
              "text-[14px] leading-[1.5] truncate " +
              (task.status === "done"
                ? "text-slate-500 line-through"
                : task.status === "cancelled"
                ? "text-slate-500 line-through"
                : "text-slate-800")
            }
          >
            {task.title}
          </span>
          {task.status === "in_progress" && (
            <span className="badge bg-indigo-50 text-indigo-600 h-[18px] shrink-0">进行中</span>
          )}
        </div>

        <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-slate-500">
          <DomainTag name={task.domain_name} color={task.domain_color} />
          <DueText task={task} />
          {!finished && task.missing_time?.includes("planned") && (
            <span className="inline-flex items-center gap-1 whitespace-nowrap text-amber-600" title="还没安排执行时间，日历上不会有它的块">
              <Clock3 size={11} />
              待排期
            </span>
          )}
          <SubtaskProgress task={task} />
          <DeferMark task={task} />
          {task.estimated_duration ? (
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <Clock3 size={11} className="opacity-0" />
              预计 {formatMinutes(task.estimated_duration)}
            </span>
          ) : null}
          {task.actual_duration ? (
            <span className="whitespace-nowrap text-slate-500">实际 {formatMinutes(task.actual_duration)}</span>
          ) : null}
        </div>
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        <div className="flex items-center gap-1 opacity-100 sm:opacity-0 sm:group-hover:opacity-100 transition">
          {task.status !== "done" && task.status !== "cancelled" && task.status !== "in_progress" && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                props.onStart();
              }}
              title="标记为进行中"
              className="w-7 h-7 rounded-lg text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 flex items-center justify-center"
            >
              <Play size={13} />
            </button>
          )}
          {finished && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                props.onReopen();
              }}
              title="重新打开"
              className="w-7 h-7 rounded-lg text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 flex items-center justify-center"
            >
              <RotateCcw size={13} />
            </button>
          )}
        </div>
        <span className={meta.dot + " hidden sm:inline-block w-1.5 h-1.5 rounded-full shrink-0"} title={meta.label} />
        <PriorityChip priority={task.priority} />
      </div>
    </div>
  );
}

/** 看板 / 四象限里的卡片 */
export function TaskCard(props: {
  task: Task;
  onOpen: () => void;
  draggable?: boolean;
  compact?: boolean;
}) {
  const { task } = props;
  return (
    <div
      onClick={props.onOpen}
      draggable={props.draggable !== false}
      onDragStart={(e) => {
        e.dataTransfer.setData("text/plain", task.id);
        e.dataTransfer.effectAllowed = "move";
      }}
      className="group bg-white border border-[#c6c6c6] rounded-xl px-2.5 py-2 cursor-pointer hover:border-indigo-300 hover:shadow-card transition"
    >
      <div className="flex items-start gap-1.5">
        <div className={"text-[13px] leading-[1.5] text-slate-800 line-clamp-2 flex-1 " + (task.status === "done" ? "text-slate-500 line-through" : "")}>
          {task.title}
        </div>
        {props.draggable !== false && (
          <GripVertical size={12} className="text-slate-400 group-hover:text-slate-500 shrink-0 mt-[2px]" />
        )}
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-slate-500">
        <DomainTag name={task.domain_name} color={task.domain_color} />
        <DueText task={task} />
        <SubtaskProgress task={task} />
        {task.defer_count > 0 && <DeferMark task={task} />}
      </div>
      <div className="mt-1.5 flex items-center justify-between">
        <PriorityChip priority={task.priority} />
        {task.subtask_total > 0 && (
          <div className="w-12 h-1 rounded-full bg-slate-100 overflow-hidden">
            <div
              className="h-full rounded-full bg-emerald-400"
              style={{ width: Math.round((task.subtask_done / task.subtask_total) * 100) + "%" }}
            />
          </div>
        )}
      </div>
    </div>
  );
}

export function StatPill(props: {
  label: string;
  value: string | number;
  tone?: "slate" | "amber" | "rose" | "indigo" | "emerald";
  onClick?: () => void;
  active?: boolean;
}) {
  const tones: Record<string, string> = {
    slate: "text-slate-700",
    amber: "text-amber-600",
    rose: "text-rose-600",
    indigo: "text-indigo-600",
    emerald: "text-emerald-600",
  };
  const Comp: any = props.onClick ? "button" : "div";
  return (
    <Comp
      onClick={props.onClick}
      className={
        "flex items-baseline gap-1.5 rounded-lg px-2.5 py-1.5 transition " +
        (props.onClick ? "hover:bg-slate-50 " : "") +
        (props.active ? "bg-slate-50 ring-1 ring-slate-200" : "")
      }
    >
      <span className={"text-[16px] font-semibold tabular-nums " + (tones[props.tone || "slate"] || tones.slate)}>
        {props.value}
      </span>
      <span className="text-[12px] text-slate-500 whitespace-nowrap">{props.label}</span>
    </Comp>
  );
}
