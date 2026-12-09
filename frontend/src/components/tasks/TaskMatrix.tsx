import React, { useState } from "react";
import type { Quadrant, Task } from "../../lib/api";
import { QUADRANT_META } from "../../lib/tasks";
import { TaskCard } from "./TaskItem";

const ORDER: Quadrant[] = ["q1", "q2", "q3", "q4"];

export default function TaskMatrix(props: {
  tasks: Task[];
  onOpen: (task: Task) => void;
  onAssign: (task: Task, quadrant: Quadrant | null) => void;
}) {
  const [dragging, setDragging] = useState<Task | null>(null);
  const [hover, setHover] = useState<string | null>(null);

  const unclassified = props.tasks.filter((t) => !t.quadrant);

  function zone(key: string, apply: (task: Task) => void) {
    return {
      onDragOver: (e: React.DragEvent) => {
        e.preventDefault();
        setHover(key);
      },
      onDragLeave: () => setHover((h) => (h === key ? null : h)),
      onDrop: (e: React.DragEvent) => {
        e.preventDefault();
        setHover(null);
        const id = e.dataTransfer.getData("text/plain");
        const task = dragging || props.tasks.filter((t) => t.id === id)[0] || null;
        setDragging(null);
        if (task) apply(task);
      },
    };
  }

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {ORDER.map((q) => {
          const meta = QUADRANT_META[q];
          const items = props.tasks.filter((t) => t.quadrant === q);
          return (
            <div
              key={q}
              {...zone(q, (task) => props.onAssign(task, q))}
              className={
                "rounded-2xl border bg-white transition " +
                (hover === q ? "border-indigo-300 ring-2 ring-indigo-100" : "border-[#c6c6c6]")
              }
              style={{ background: hover === q ? meta.soft : undefined }}
            >
              <div className="flex items-center gap-2 px-3.5 pt-3 pb-2">
                <span className="w-[3px] h-3.5 rounded-full" style={{ background: meta.accent }} />
                <span className="text-[13px] font-medium text-slate-800">{meta.label}</span>
                <span className="badge bg-slate-100 text-slate-500 h-[18px] hidden sm:inline-flex">{meta.short}</span>
                <div className="flex-1" />
                <span className="text-[12px] text-slate-500 tabular-nums">{items.length}</span>
              </div>
              <div className="px-2.5 pb-3 space-y-2 min-h-[104px]">
                {items.map((task) => (
                  <div key={task.id} onDragStart={() => setDragging(task)} onDragEnd={() => setDragging(null)}>
                    <TaskCard task={task} onOpen={() => props.onOpen(task)} />
                  </div>
                ))}
                {!items.length && (
                  <div className="h-[88px] rounded-xl border border-dashed border-slate-300 flex items-center justify-center text-center px-4">
                    <span className="text-[12px] text-slate-500 leading-relaxed">{meta.desc}</span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div
        {...zone("none", (task) => props.onAssign(task, null))}
        className={
          "rounded-2xl border border-dashed px-3.5 py-3 transition " +
          (hover === "none" ? "border-indigo-300 bg-indigo-50/40" : "border-slate-300 bg-slate-50/50")
        }
      >
        <div className="flex items-center gap-2 mb-2">
          <span className="text-[13px] font-medium text-slate-600">还没判断象限</span>
          <span className="text-[12px] text-slate-500">{unclassified.length}</span>
          <div className="flex-1" />
          <span className="text-[11px] text-slate-500 hidden sm:inline">把卡片拖进上面的格子，或从格子里拖回来</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {unclassified.map((task) => (
            <div
              key={task.id}
              className="w-[220px]"
              onDragStart={() => setDragging(task)}
              onDragEnd={() => setDragging(null)}
            >
              <TaskCard task={task} onOpen={() => props.onOpen(task)} />
            </div>
          ))}
          {!unclassified.length && <span className="text-[12px] text-slate-500 py-2">全部任务都已归类。</span>}
        </div>
      </div>
    </div>
  );
}
