import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlarmClock, Check, Loader2, Play, Plus, RotateCcw, Trash2, X } from "lucide-react";
import { api, Domain, ProjectOption, Task, TaskStatus } from "../../lib/api";
import {
  PRIORITY_META,
  QUADRANT_META,
  STATUS_META,
  STATUS_ORDER,
  canTransition,
  dateToLocalInput,
  formatMinutes,
  formatStamp,
  fromLocalInput,
  toLocalInput,
} from "../../lib/tasks";
import { useToast } from "../Toast";
import { SPACE_META } from "../../lib/space";

type Mode = { kind: "edit"; id: string } | { kind: "create"; status?: TaskStatus; quadrant?: string | null };

function errText(e: unknown) {
  return (e as { message?: string })?.message || "操作失败，请重试";
}

export default function TaskDrawer(props: {
  mode: Mode | null;
  domains: Domain[];
  projects: ProjectOption[];
  onClose: () => void;
  onChanged: () => void;
}) {
  const { mode } = props;
  if (!mode) return null;
  return <DrawerInner {...props} mode={mode} />;
}

function DrawerInner(props: {
  mode: Mode;
  domains: Domain[];
  projects: ProjectOption[];
  onClose: () => void;
  onChanged: () => void;
}) {
  const toast = useToast();
  const qc = useQueryClient();
  const editing = props.mode.kind === "edit";
  const taskId = editing ? (props.mode as { id: string }).id : null;

  const query = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => api.get<Task>("/tasks/" + taskId),
    enabled: !!taskId,
  });

  const [task, setTask] = useState<Task | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [newSub, setNewSub] = useState("");
  const [deferOpen, setDeferOpen] = useState(false);
  const [deferDate, setDeferDate] = useState("");
  const [deferReason, setDeferReason] = useState("");

  // 打开不同任务时重置本地状态（只在 id 变化时执行，避免保存后被覆盖）
  useEffect(() => {
    if (query.data && query.data.id === taskId) {
      setTask(query.data);
      setTitle(query.data.title);
      setDescription(query.data.description || "");
      setDeferOpen(false);
      setDeferReason("");
    }
  }, [query.data, taskId]);

  useEffect(() => {
    if (!editing) {
      setTask(null);
      setTitle("");
      setDescription("");
      setDeferOpen(false);
      const d = new Date();
      d.setDate(d.getDate() + 1);
      d.setHours(18, 0, 0, 0);
      setDeferDate(dateToLocalInput(d));
    }
  }, [editing, props.mode]);

  const refresh = () => {
    props.onChanged();
    qc.invalidateQueries({ queryKey: ["task", taskId] });
  };

  const save = useMutation({
    mutationFn: (patch: Record<string, unknown>) => api.put<Task>("/tasks/" + taskId, patch),
    onSuccess: (data) => {
      setTask(data);
      refresh();
    },
    onError: (e) => toast.error(errText(e)),
  });

  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Task>("/tasks", body),
    onSuccess: () => {
      toast.success("已创建");
      props.onChanged();
      props.onClose();
    },
    onError: (e) => toast.error(errText(e)),
  });

  const action = useMutation({
    mutationFn: (p: { path: string; body?: Record<string, unknown> }) =>
      api.post<Task>("/tasks/" + taskId + p.path, p.body || {}),
    onSuccess: (data, variables) => {
      setTask(data);
      refresh();
      if (variables.path === "/complete") toast.success("完成了");
      if (variables.path === "/cancel") toast.info("已取消");
      if (variables.path === "/defer") {
        toast.info("已延期，记得重新安排时间");
        setDeferOpen(false);
        setDeferReason("");
      }
      if (variables.path === "/reopen") toast.info("已重新打开");
      if (variables.path === "/start") toast.info("已标记为进行中");
    },
    onError: (e) => toast.error(errText(e)),
  });

  const remove = useMutation({
    mutationFn: () => api.del("/tasks/" + taskId + "?confirm=true"),
    onSuccess: () => {
      toast.success("任务已删除");
      props.onChanged();
      props.onClose();
    },
    onError: (e) => toast.error(errText(e)),
  });

  const subMut = useMutation({
    mutationFn: (p: { path: string; method: "post" | "put" | "del"; body?: Record<string, unknown> }) => {
      const url = "/tasks/" + taskId + p.path;
      if (p.method === "post") return api.post<Task>(url, p.body || {});
      if (p.method === "put") return api.put<Task>(url, p.body || {});
      return api.del<Task>(url);
    },
    onSuccess: (data) => {
      setTask(data);
      refresh();
    },
    onError: (e) => toast.error(errText(e)),
  });

  const draftQuadrant = props.mode.kind === "create" ? props.mode.quadrant : null;
  const [priority, setPriority] = useState<string>("P2");
  const [newDomain, setNewDomain] = useState<string>("");
  const [newDue, setNewDue] = useState<string>("");
  const [newEst, setNewEst] = useState<string>("");
  const [newQuadrant, setNewQuadrant] = useState<string>(draftQuadrant || "");
  const [newStatus, setNewStatus] = useState<string>(
    props.mode.kind === "create" ? props.mode.status || "inbox" : "inbox"
  );

  const liveDomains = useMemo(() => props.domains.filter((d) => !d.is_hidden), [props.domains]);

  function submitCreate() {
    if (!title.trim()) {
      toast.error("先写一句要做什么");
      return;
    }
    const body: Record<string, unknown> = {
      title: title.trim(),
      status: newStatus,
      priority,
      description: description.trim() || null,
      domain_id: newDomain || null,
      due_date: fromLocalInput(newDue),
      estimated_duration: newEst ? Number(newEst) : null,
      quadrant: newQuadrant || null,
    };
    create.mutate(body);
  }

  const busy = save.isPending || action.isPending || subMut.isPending;

  // ---------- 创建模式 ----------
  if (!editing) {
    return (
      <Shell onClose={props.onClose} title="新建任务">
        <div className="space-y-4">
          <div>
            <input
              autoFocus
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") submitCreate();
              }}
              placeholder="要做什么？"
              className="w-full text-[16px] font-medium text-slate-900 outline-none placeholder:text-slate-500 py-1"
            />
            <div className="h-px bg-slate-100 mt-2" />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="label">状态</span>
              <select className="input" value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
                {STATUS_ORDER.filter((s) => s !== "done" && s !== "cancelled").map((s) => (
                  <option key={s} value={s}>
                    {STATUS_META[s].label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">优先级</span>
              <select className="input" value={priority} onChange={(e) => setPriority(e.target.value)}>
                {Object.keys(PRIORITY_META).map((p) => (
                  <option key={p} value={p}>
                    {PRIORITY_META[p].label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">领域</span>
              <select className="input" value={newDomain} onChange={(e) => setNewDomain(e.target.value)}>
                <option value="">不指定</option>
                {liveDomains.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">四象限</span>
              <select className="input" value={newQuadrant} onChange={(e) => setNewQuadrant(e.target.value)}>
                <option value="">还没判断</option>
                {(Object.keys(QUADRANT_META) as Array<keyof typeof QUADRANT_META>).map((q) => (
                  <option key={q} value={q}>
                    {QUADRANT_META[q].label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">截止时间</span>
              <input
                type="datetime-local"
                className="input"
                value={newDue}
                onChange={(e) => setNewDue(e.target.value)}
              />
            </label>
            <label className="block">
              <span className="label">预计耗时（分钟）</span>
              <input
                type="number"
                min={0}
                max={1440}
                className="input"
                value={newEst}
                onChange={(e) => setNewEst(e.target.value)}
                placeholder="如 45"
              />
            </label>
          </div>

          <label className="block">
            <span className="label">描述</span>
            <textarea
              className="input h-24 py-2 resize-none"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="补充上下文，之后不用再回忆"
            />
          </label>

          <div className="flex items-center gap-2 pt-1">
            <button className="btn-primary" disabled={create.isPending} onClick={submitCreate}>
              {create.isPending && <Loader2 size={14} className="animate-spin" />}
              创建任务
            </button>
            <button className="btn-ghost" onClick={props.onClose}>
              取消
            </button>
          </div>
        </div>
      </Shell>
    );
  }

  // ---------- 编辑模式 ----------
  if (query.isLoading || !task) {
    return (
      <Shell onClose={props.onClose} title="任务详情">
        <div className="text-[13px] text-slate-500 py-8 text-center">读取中…</div>
      </Shell>
    );
  }

  const meta = STATUS_META[task.status];
  const dirtyTitle = title !== task.title;
  const dirtyDesc = description !== (task.description || "");

  return (
    <Shell onClose={props.onClose} title="任务详情" subtitle={busy ? "保存中…" : "改动自动保存"}>
      <div className="space-y-5">
        {/* 标题 */}
        <div>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onBlur={() => {
              if (dirtyTitle && title.trim()) save.mutate({ title: title.trim() });
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            }}
            className="w-full text-[16px] font-medium text-slate-900 outline-none py-1"
          />
          <div className="h-px bg-slate-100 mt-2" />
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-slate-500">
            <span>创建于 {formatStamp(task.created_at)}</span>
            {task.completed_at && <span className="text-emerald-600">完成于 {formatStamp(task.completed_at)}</span>}
            {task.defer_count > 0 && (
              <span className="text-rose-500">
                延期 {task.defer_count} 次
                {task.defer_reason ? "（" + task.defer_reason + "）" : ""}
              </span>
            )}
          </div>
        </div>

        {/* 状态 */}
        <div>
          <span className="label">状态</span>
          <div className="flex flex-wrap gap-1.5">
            {STATUS_ORDER.map((s) => {
              const allowed = s === task.status || canTransition(task.status, s);
              const active = s === task.status;
              return (
                <button
                  key={s}
                  type="button"
                  disabled={!allowed || busy}
                  onClick={() => save.mutate({ status: s })}
                  title={allowed ? meta.hint : "当前状态不能直接切换到「" + STATUS_META[s].label + "」"}
                  className={
                    "inline-flex items-center gap-1.5 h-7 px-2.5 rounded-lg text-[12px] border transition " +
                    (active
                      ? "border-slate-300 bg-slate-900 text-white"
                      : allowed
                      ? "border-[#e0e0e0] bg-white text-slate-600 hover:border-slate-300"
                      : "border-slate-200 bg-slate-50 text-slate-500 cursor-not-allowed")
                  }
                >
                  <span className={"w-1.5 h-1.5 rounded-full " + STATUS_META[s].dot} />
                  {STATUS_META[s].label}
                </button>
              );
            })}
          </div>
        </div>

        {/* 空间：建错了可以搬过去 */}
        <div>
          <span className="label">属于哪个空间</span>
          <div className="mt-1 flex gap-1.5">
            {(["life", "work"] as const).map((sp) => {
              const on = (task.space || "life") === sp;
              return (
                <button
                  key={sp}
                  onClick={() => {
                    if (on) return;
                    save.mutate(
                      { space: sp },
                      {
                        onSuccess: () =>
                          toast.info("已移到「" + SPACE_META[sp].label + "」，切过去就能看到"),
                      }
                    );
                  }}
                  className={
                    "px-3 h-8 rounded-lg border text-[12px] transition " +
                    (on
                      ? "border-indigo-300 bg-indigo-50 text-indigo-700 font-medium"
                      : "border-[#e0e0e0] bg-white text-slate-600 hover:border-slate-300")
                  }
                >
                  {SPACE_META[sp].label}
                  <span className="ml-1 text-[11px] text-slate-500">{SPACE_META[sp].hint}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* 字段 */}
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="label">优先级</span>
            <select
              className="input"
              value={task.priority}
              onChange={(e) => save.mutate({ priority: e.target.value })}
            >
              {Object.keys(PRIORITY_META).map((p) => (
                <option key={p} value={p}>
                  {PRIORITY_META[p].label}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="label">四象限</span>
            <select
              className="input"
              value={task.quadrant || ""}
              onChange={(e) => save.mutate({ quadrant: e.target.value || null })}
            >
              <option value="">还没判断</option>
              {(Object.keys(QUADRANT_META) as Array<keyof typeof QUADRANT_META>).map((q) => (
                <option key={q} value={q}>
                  {QUADRANT_META[q].label}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="label">领域</span>
            <select
              className="input"
              value={task.domain_id || ""}
              onChange={(e) => save.mutate({ domain_id: e.target.value || null })}
            >
              <option value="">不指定</option>
              {liveDomains.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="label">所属项目</span>
            <select
              className="input"
              value={task.project_id || ""}
              onChange={(e) => save.mutate({ project_id: e.target.value || null })}
            >
              <option value="">不指定</option>
              {props.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block col-span-2">
            <span className="label">截止时间</span>
            <input
              type="datetime-local"
              className="input"
              value={toLocalInput(task.due_date)}
              onChange={(e) => save.mutate({ due_date: fromLocalInput(e.target.value) })}
            />
          </label>
          <label className="block">
            <span className="label">预计耗时（分钟）</span>
            <input
              type="number"
              min={0}
              max={1440}
              className="input"
              defaultValue={task.estimated_duration || ""}
              onBlur={(e) => {
                const v = e.target.value ? Number(e.target.value) : null;
                if (v !== task.estimated_duration) save.mutate({ estimated_duration: v });
              }}
            />
          </label>
          <label className="block">
            <span className="label">实际耗时（分钟）</span>
            <input
              type="number"
              min={0}
              max={1440}
              className="input"
              defaultValue={task.actual_duration || ""}
              onBlur={(e) => {
                const v = e.target.value ? Number(e.target.value) : null;
                if (v !== task.actual_duration) save.mutate({ actual_duration: v });
              }}
            />
          </label>
        </div>

        {task.estimated_duration && task.actual_duration ? (
          <div className="text-[12px] text-slate-500">
            估时准确度：
            <span className={task.actual_duration > task.estimated_duration ? "text-rose-600" : "text-emerald-600"}>
              {task.actual_duration > task.estimated_duration ? "超了 " : "省了 "}
              {formatMinutes(Math.abs(task.actual_duration - task.estimated_duration))}
            </span>
          </div>
        ) : null}

        {/* 描述 */}
        <div>
          <span className="label">描述</span>
          <textarea
            className="input h-28 py-2 resize-none"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            onBlur={() => {
              if (dirtyDesc) save.mutate({ description: description.trim() || null });
            }}
            placeholder="补充上下文、链接、判断依据…"
          />
        </div>

        {/* 子任务 */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <span className="label mb-0">
              子任务
              {task.subtask_total > 0 && (
                <span className="ml-1.5 text-slate-500 font-normal">
                  {task.subtask_done}/{task.subtask_total}
                </span>
              )}
            </span>
          </div>
          <div className="space-y-1">
            {task.subtasks.map((s) => (
              <div key={s.id} className="group flex items-center gap-2 px-1.5 py-1 rounded-lg hover:bg-slate-50">
                <button
                  type="button"
                  onClick={() =>
                    subMut.mutate({
                      path: "/subtasks/" + s.id,
                      method: "put",
                      body: { is_done: !s.is_done },
                    })
                  }
                  className={
                    "w-[16px] h-[16px] rounded-[5px] border flex items-center justify-center shrink-0 transition " +
                    (s.is_done ? "bg-emerald-500 border-emerald-500 text-white" : "border-slate-300 text-transparent hover:border-emerald-400")
                  }
                >
                  <Check size={10} strokeWidth={3.5} />
                </button>
                <span className={"text-[13px] flex-1 truncate " + (s.is_done ? "text-slate-500 line-through" : "text-slate-700")}>
                  {s.title}
                </span>
                <button
                  type="button"
                  onClick={() => subMut.mutate({ path: "/subtasks/" + s.id, method: "del" })}
                  className="w-6 h-6 rounded text-slate-500 hover:text-rose-500 hover:bg-rose-50 flex items-center justify-center opacity-0 group-hover:opacity-100 transition"
                >
                  <X size={12} />
                </button>
              </div>
            ))}
            <div className="flex items-center gap-1.5 px-1.5 pt-0.5">
              <Plus size={13} className="text-slate-500" />
              <input
                value={newSub}
                onChange={(e) => setNewSub(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && newSub.trim()) {
                    subMut.mutate({ path: "/subtasks", method: "post", body: { title: newSub.trim() } });
                    setNewSub("");
                  }
                }}
                placeholder="加一步，回车确认"
                className="flex-1 text-[13px] outline-none placeholder:text-slate-500 py-1"
              />
            </div>
          </div>
        </div>

        {/* 延期 */}
        {deferOpen && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 space-y-2.5">
            <div className="text-[12px] text-amber-800 font-medium flex items-center gap-1.5">
              <AlarmClock size={13} /> 延期到什么时候？
            </div>
            <input
              type="datetime-local"
              className="input"
              value={deferDate}
              onChange={(e) => setDeferDate(e.target.value)}
            />
            <input
              className="input"
              placeholder="原因（可留空，写下来以后能看出模式）"
              value={deferReason}
              onChange={(e) => setDeferReason(e.target.value)}
            />
            <div className="flex gap-2">
              <button
                className="btn-primary h-8"
                disabled={busy}
                onClick={() =>
                  action.mutate({
                    path: "/defer",
                    body: { new_due: fromLocalInput(deferDate), reason: deferReason.trim() || null },
                  })
                }
              >
                确认延期
              </button>
              <button className="btn-ghost h-8" onClick={() => setDeferOpen(false)}>
                取消
              </button>
            </div>
            <p className="text-[11px] text-amber-700/80 leading-relaxed">
              系统会记录「延期前原定的时间」，用于以后分析你总在什么类型的事情上延期。
            </p>
          </div>
        )}

        {/* 操作 */}
        <div className="pt-1 flex flex-wrap items-center gap-2 border-t border-slate-200">
          <div className="pt-3 flex flex-wrap items-center gap-2">
            {task.status !== "done" && (
              <button
                className="btn-primary h-8"
                disabled={busy}
                onClick={() => action.mutate({ path: "/complete" })}
              >
                <Check size={14} /> 完成
              </button>
            )}
            {(task.status === "inbox" || task.status === "todo" || task.status === "deferred") && (
              <button className="btn-ghost h-8" disabled={busy} onClick={() => action.mutate({ path: "/start" })}>
                <Play size={13} /> 开始
              </button>
            )}
            {task.status !== "done" && task.status !== "cancelled" && (
              <button
                className="btn-ghost h-8"
                onClick={() => {
                  if (!deferDate) {
                    const d = new Date();
                    d.setDate(d.getDate() + 1);
                    d.setHours(18, 0, 0, 0);
                    setDeferDate(dateToLocalInput(d));
                  }
                  setDeferOpen((v) => !v);
                }}
              >
                <AlarmClock size={13} /> 延期
              </button>
            )}
            {(task.status === "done" || task.status === "cancelled") && (
              <button className="btn-ghost h-8" disabled={busy} onClick={() => action.mutate({ path: "/reopen" })}>
                <RotateCcw size={13} /> 重新打开
              </button>
            )}
            <button
              className="btn-quiet h-8 text-slate-500 hover:text-rose-600"
              disabled={busy}
              onClick={() => {
                if (window.confirm("删除任务「" + task.title + "」？\n删除后不再出现在列表中，统计里也不计入。")) {
                  remove.mutate();
                }
              }}
            >
              <Trash2 size={13} /> 删除
            </button>
          </div>
        </div>
      </div>
    </Shell>
  );
}

function Shell(props: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") props.onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props.onClose]);

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px]" onClick={props.onClose} />
      <div className="relative w-full sm:w-[452px] h-full bg-white shadow-2xl flex flex-col animate-in">
        <div className="h-12 shrink-0 px-4 flex items-center gap-2 border-b border-[#e0e0e0]">
          <span className="text-[13px] font-medium text-slate-700">{props.title}</span>
          {props.subtitle && <span className="text-[11px] text-slate-500">{props.subtitle}</span>}
          <div className="flex-1" />
          <button
            onClick={props.onClose}
            className="w-8 h-8 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 flex items-center justify-center"
          >
            <X size={16} />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-4 py-4">{props.children}</div>
      </div>
    </div>
  );
}
