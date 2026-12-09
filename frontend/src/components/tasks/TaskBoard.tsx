import React, { useState } from "react";
import { Plus } from "lucide-react";
import type { Task, TaskStatus } from "../../lib/api";
import { BOARD_COLUMNS, STATUS_META, canTransition } from "../../lib/tasks";
import { TaskCard } from "./TaskItem";

export default function TaskBoard(props: {
  tasks: Task[];
  columns?: TaskStatus[];
  onOpen: (task: Task) => void;
  onMove: (task: Task, status: TaskStatus) => void;
  onCreateIn?: (status: TaskStatus) => void;
}) {
  const [dragging, setDragging] = useState<Task | null>(null);
  const [hover, setHover] = useState<TaskStatus | null>(null);
  const columns = props.columns && props.columns.length ? props.columns : BOARD_COLUMNS;
  const solo = columns.length === 1;

  return (
    <div className="-mx-1 overflow-x-auto pb-2">
      <div className="flex gap-3 px-1 min-w-max">
        {columns.map((status) => {
          const meta = STATUS_META[status];
          const items = props.tasks.filter((t) => t.status === status);
          const valid = !dragging || canTransition(dragging.status, status);
          return (
            <div
              key={status}
              onDragOver={(e) => {
                if (!valid) return;
                e.preventDefault();
                setHover(status);
              }}
              onDragLeave={() => setHover((h) => (h === status ? null : h))}
              onDrop={(e) => {
                e.preventDefault();
                setHover(null);
                const id = e.dataTransfer.getData("text/plain");
                const task = dragging || props.tasks.filter((t) => t.id === id)[0];
                setDragging(null);
                if (task && task.status !== status && canTransition(task.status, status)) {
                  props.onMove(task, status);
                }
              }}
              className={
                (solo ? "w-full min-w-[260px]" : "w-[232px] shrink-0") + " rounded-2xl border transition " +
                (valid ? "border-[#c6c6c6] bg-slate-50/60" : "border-dashed border-slate-300 bg-slate-50/30 opacity-40") +
                (hover === status ? " ring-2 ring-indigo-300 bg-indigo-50/40" : "")
              }
            >
              <div className="flex items-center gap-1.5 px-3 pt-2.5 pb-2">
                <span className={meta.dot + " w-1.5 h-1.5 rounded-full"} />
                <span className="text-[13px] font-medium text-slate-700">{meta.label}</span>
                <span className="text-[11px] text-slate-500 tabular-nums">{items.length}</span>
                <div className="flex-1" />
                {props.onCreateIn && (
                  <button
                    type="button"
                    onClick={() => props.onCreateIn && props.onCreateIn(status)}
                    className="w-6 h-6 rounded-md text-slate-500 hover:text-indigo-600 hover:bg-white flex items-center justify-center"
                    title={"在「" + meta.label + "」新建任务"}
                  >
                    <Plus size={13} />
                  </button>
                )}
              </div>

              <div className="px-2 pb-2 space-y-2 min-h-[80px] max-h-[calc(100vh-330px)] overflow-y-auto">
                {items.map((task) => (
                  <div
                    key={task.id}
                    onDragStart={() => setDragging(task)}
                    onDragEnd={() => setDragging(null)}
                  >
                    <TaskCard task={task} onOpen={() => props.onOpen(task)} />
                  </div>
                ))}
                {!items.length && (
                  <div className="text-[12px] text-slate-500 text-center py-5 select-none">
                    {meta.hint}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
