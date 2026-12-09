import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarClock,
  Check,
  ChevronRight,
  CircleCheck,
  Flag,
  Loader2,
  Pencil,
  Plus,
  Target,
  Trash2,
  X,
} from "lucide-react";
import { api, Domain, Milestone, ProjectDetail, ProjectStatus } from "../../lib/api";
import { STATUS_META, formatDue, formatMinutes } from "../../lib/tasks";
import { useToast } from "../Toast";
import { ProjectFormValues } from "./ProjectCreate";

const STATUS_LABEL: Record<ProjectStatus, string> = {
  active: "进行中",
  paused: "已暂停",
  completed: "已完成",
  archived: "已归档",
};

export default function ProjectDrawer(props: {
  projectId: string | null;
  domains: Domain[];
  onClose: () => void;
  onChanged: () => void;
}) {
  if (!props.projectId) return null;
  return <Inner key={props.projectId} {...props} projectId={props.projectId} />;
}

function Inner(props: {
  projectId: string;
  domains: Domain[];
  onClose: () => void;
  onChanged: () => void;
}) {
  const toast = useToast();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<ProjectFormValues | null>(null);
  const [newMilestone, setNewMilestone] = useState("");
  const [newMilestoneDate, setNewMilestoneDate] = useState("");
  const [newTask, setNewTask] = useState("");
  const [taskMilestone, setTaskMilestone] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  const query = useQuery({
    queryKey: ["project", props.projectId],
    queryFn: () => api.get<ProjectDetail>("/projects/" + props.projectId),
  });

  const data = query.data;

  useEffect(() => {
    if (data && !editing) {
      setForm({
        name: data.name,
        domain_id: data.domain_id || "",
        goal: data.goal || "",
        description: data.description || "",
        start_date: data.start_date || "",
        due_date: data.due_date || "",
        status: data.status,
      });
    }
  }, [data, editing]);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["project", props.projectId] });
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    props.onChanged();
  };

  const saveInfo = useMutation({
    mutationFn: () =>
      api.put("/projects/" + props.projectId, {
        name: form?.name.trim(),
        domain_id: form?.domain_id || null,
        goal: form?.goal.trim() || null,
        description: form?.description.trim() || null,
        start_date: form?.start_date || null,
        due_date: form?.due_date || null,
        status: form?.status,
      }),
    onSuccess: () => {
      toast.success("已保存");
      setEditing(false);
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const setStatus = useMutation({
    mutationFn: (status: string) => api.put("/projects/" + props.projectId, { status }),
    onSuccess: () => {
      toast.success("状态已更新");
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const addMilestone = useMutation({
    mutationFn: () =>
      api.post("/projects/" + props.projectId + "/milestones", {
        name: newMilestone.trim(),
        due_date: newMilestoneDate || null,
      }),
    onSuccess: () => {
      setNewMilestone("");
      setNewMilestoneDate("");
      toast.success("阶段已添加");
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const patchMilestone = useMutation({
    mutationFn: (input: { id: string; body: Record<string, unknown> }) =>
      api.put("/projects/" + props.projectId + "/milestones/" + input.id, input.body),
    onSuccess: () => refresh(),
    onError: (e) => toast.error((e as Error).message),
  });

  const removeMilestone = useMutation({
    mutationFn: (id: string) =>
      api.del("/projects/" + props.projectId + "/milestones/" + id),
    onSuccess: () => {
      toast.success("阶段已删除，关联任务保留");
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const addTask = useMutation({
    mutationFn: () =>
      api.post("/tasks", {
        title: newTask.trim(),
        project_id: props.projectId,
        milestone_id: taskMilestone || null,
        status: "todo",
        domain_id: data?.domain_id || null,
      }),
    onSuccess: () => {
      setNewTask("");
      toast.success("任务已加入项目");
      refresh();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const completeTask = useMutation({
    mutationFn: (id: string) => api.post("/tasks/" + id + "/complete", {}),
    onSuccess: () => refresh(),
    onError: (e) => toast.error((e as Error).message),
  });

  const removeProject = useMutation({
    mutationFn: () => api.del("/projects/" + props.projectId + "?confirm=true"),
    onSuccess: () => {
      toast.success("项目已删除，任务已保留");
      qc.invalidateQueries({ queryKey: ["projects"] });
      props.onClose();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const openTasks = (data?.tasks || []).filter((t) => t.status !== "done");
  const doneTasks = (data?.tasks || []).filter((t) => t.status === "done");

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px]" onClick={props.onClose} />
      <div className="relative w-full sm:w-[520px] h-full bg-white shadow-2xl flex flex-col animate-in">
        <div className="h-12 shrink-0 px-4 flex items-center gap-2 border-b border-[#e0e0e0]">
          <Target size={15} className="text-slate-500" />
          <span className="text-[13px] font-medium text-slate-700">项目详情</span>
          <div className="flex-1" />
          <button
            onClick={() => setEditing((v) => !v)}
            className="h-7 px-2 rounded-lg text-[12px] text-slate-600 hover:bg-slate-100 flex items-center gap-1"
          >
            <Pencil size={12} /> {editing ? "取消编辑" : "编辑"}
          </button>
          <button
            onClick={props.onClose}
            className="w-8 h-8 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 flex items-center justify-center"
          >
            <X size={16} />
          </button>
        </div>

        {query.isLoading || !data ? (
          <div className="p-4 space-y-3">
            <div className="animate-pulse bg-slate-100 rounded-lg h-6 w-40" />
            <div className="animate-pulse bg-slate-100 rounded-lg h-20 w-full" />
          </div>
        ) : (
          <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
            {/* 基本信息 */}
            {editing && form ? (
              <div className="space-y-2.5">
                <label className="block">
                  <span className="label">项目名称</span>
                  <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
                </label>
                <label className="block">
                  <span className="label">目标成果</span>
                  <textarea
                    className="input min-h-[60px] resize-y"
                    value={form.goal}
                    onChange={(e) => setForm({ ...form, goal: e.target.value })}
                  />
                </label>
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="label">领域</span>
                    <select
                      className="input"
                      value={form.domain_id}
                      onChange={(e) => setForm({ ...form, domain_id: e.target.value })}
                    >
                      <option value="">不指定</option>
                      {props.domains.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block">
                    <span className="label">状态</span>
                    <select
                      className="input"
                      value={form.status}
                      onChange={(e) => setForm({ ...form, status: e.target.value })}
                    >
                      {Object.keys(STATUS_LABEL).map((s) => (
                        <option key={s} value={s}>
                          {STATUS_LABEL[s as ProjectStatus]}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="label">开始日期</span>
                    <input
                      type="date"
                      className="input"
                      value={form.start_date}
                      onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                    />
                  </label>
                  <label className="block">
                    <span className="label">截止日期</span>
                    <input
                      type="date"
                      className="input"
                      value={form.due_date}
                      onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                    />
                  </label>
                </div>
                <label className="block">
                  <span className="label">说明</span>
                  <textarea
                    className="input min-h-[52px] resize-y"
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                  />
                </label>
                <div className="flex justify-end">
                  <button onClick={() => saveInfo.mutate()} disabled={saveInfo.isPending} className="btn-primary h-8">
                    {saveInfo.isPending && <Loader2 size={13} className="animate-spin" />} 保存
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div>
                  <h2 className="text-[17px] font-semibold text-slate-900 leading-snug">{data.name}</h2>
                  <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                    <span
                      className="badge"
                      style={{ backgroundColor: data.status_color + "18", color: data.status_color }}
                    >
                      {data.status_label}
                    </span>
                    {data.domain_name && (
                      <span className="badge bg-slate-100 text-slate-600">
                        <span
                          className="w-1.5 h-1.5 rounded-full mr-0.5"
                          style={{ backgroundColor: data.domain_color || "#8d8d8d" }}
                        />
                        {data.domain_name}
                      </span>
                    )}
                    {data.due_date && (
                      <span className={"text-[12px] " + (data.is_overdue ? "text-rose-600" : "text-slate-500")}>
                        截止 {data.due_date}
                        {data.days_left !== null && (
                          <span className="ml-1 text-slate-500">
                            {data.days_left >= 0 ? "剩 " + data.days_left + " 天" : "已超 " + -data.days_left + " 天"}
                          </span>
                        )}
                      </span>
                    )}
                  </div>
                  {data.goal && (
                    <div className="mt-2.5 rounded-lg bg-indigo-50/60 border border-indigo-200 px-3 py-2">
                      <div className="text-[11px] text-indigo-500 mb-0.5">目标成果</div>
                      <div className="text-[13px] text-indigo-900 leading-relaxed whitespace-pre-line">{data.goal}</div>
                    </div>
                  )}
                  {data.description && (
                    <p className="text-[12px] text-slate-500 mt-2 leading-relaxed whitespace-pre-line">
                      {data.description}
                    </p>
                  )}
                </div>

                <div className="flex gap-1.5">
                  {(["active", "paused", "completed", "archived"] as ProjectStatus[]).map((s) => (
                    <button
                      key={s}
                      onClick={() => setStatus.mutate(s)}
                      disabled={data.status === s}
                      className={
                        "h-7 px-2.5 rounded-md text-[12px] border transition " +
                        (data.status === s
                          ? "border-transparent bg-slate-800 text-white"
                          : "border-slate-300 text-slate-500 hover:bg-slate-50")
                      }
                    >
                      {STATUS_LABEL[s]}
                    </button>
                  ))}
                </div>
              </>
            )}

            {/* 进度：只用真实任务算 */}
            <div className="rounded-xl border border-[#e0e0e0] px-3.5 py-3">
              <div className="flex items-baseline justify-between">
                <span className="text-[13px] font-medium text-slate-700">真实进度</span>
                <span className="text-[19px] font-semibold text-slate-900 tabular-nums">{data.percent}%</span>
              </div>
              <div className="mt-1.5 h-2 rounded-full bg-slate-100 overflow-hidden">
                <div
                  className="h-full rounded-full bg-indigo-500 transition-all"
                  style={{ width: Math.min(data.percent, 100) + "%" }}
                />
              </div>
              <div className="mt-1.5 text-[12px] text-slate-500">
                {data.progress.has_tasks ? (
                  <>
                    完成 {data.progress.task_done} / {data.progress.task_total} 个任务
                    {data.progress.total_minutes > 0 && (
                      <span className="text-slate-500">
                        {" · "}预计耗时 {formatMinutes(data.progress.done_minutes)} /{" "}
                        {formatMinutes(data.progress.total_minutes)}
                      </span>
                    )}
                  </>
                ) : (
                  "还没有拆解任务，所以进度是 0 —— 进度只由真实任务完成情况决定"
                )}
              </div>
              {data.overdue_tasks > 0 && (
                <div className="mt-1 text-[12px] text-rose-600">⚠ 有 {data.overdue_tasks} 个任务已逾期</div>
              )}
            </div>

            {/* 阶段与里程碑 */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="text-[13px] font-medium text-slate-700">
                  阶段与里程碑
                  <span className="text-slate-500 font-normal ml-1">
                    {data.milestone_done}/{data.milestone_total}
                  </span>
                </span>
              </div>
              <div className="space-y-1">
                {data.milestones.map((m: Milestone, idx: number) => (
                  <div
                    key={m.id}
                    className={
                      "group flex items-start gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-50 " +
                      (m.is_done ? "opacity-70" : "")
                    }
                  >
                    <button
                      onClick={() => patchMilestone.mutate({ id: m.id, body: { is_done: !m.is_done } })}
                      className={
                        "w-[17px] h-[17px] mt-[2px] rounded-full border flex items-center justify-center shrink-0 transition " +
                        (m.is_done
                          ? "bg-emerald-500 border-emerald-500 text-white"
                          : "border-slate-300 hover:border-indigo-400 text-transparent")
                      }
                      title={m.is_done ? "标记为未完成" : "标记完成"}
                    >
                      <Check size={11} />
                    </button>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="text-[11px] text-slate-500 tabular-nums w-4">{idx + 1}</span>
                        <span
                          className={
                            "text-[13px] leading-snug " + (m.is_done ? "text-slate-500 line-through" : "text-slate-800")
                          }
                        >
                          {m.name}
                        </span>
                        {m.task_total > 0 && (
                          <span className="text-[11px] text-slate-500">
                            {m.task_done}/{m.task_total} 任务
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 mt-0.5 pl-5 text-[11px] text-slate-500">
                        <input
                          type="date"
                          value={m.due_date || ""}
                          onChange={(e) =>
                            patchMilestone.mutate({ id: m.id, body: { due_date: e.target.value || null } })
                          }
                          className={
                            "bg-transparent border-0 p-0 w-[104px] text-[11px] focus:outline-none focus:ring-0 " +
                            (m.is_overdue ? "text-rose-500" : "text-slate-500")
                          }
                        />
                        {m.days_left !== null && (
                          <span className={m.is_overdue ? "text-rose-500" : ""}>
                            {m.days_left >= 0 ? "剩 " + m.days_left + " 天" : "逾期 " + -m.days_left + " 天"}
                          </span>
                        )}
                        {m.percent > 0 && m.percent < 100 && <span>· {m.percent}%</span>}
                      </div>
                    </div>
                    <button
                      onClick={() => removeMilestone.mutate(m.id)}
                      className="opacity-0 group-hover:opacity-100 w-6 h-6 rounded text-slate-500 hover:text-rose-600 hover:bg-rose-50 flex items-center justify-center shrink-0"
                      title="删除该阶段（任务保留）"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}
              </div>

              <div className="mt-2 flex gap-1.5">
                <input
                  className="input-sm flex-1"
                  placeholder="加一个阶段，如「发音训练」"
                  value={newMilestone}
                  onChange={(e) => setNewMilestone(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && newMilestone.trim()) addMilestone.mutate();
                  }}
                />
                <input
                  type="date"
                  className="input-sm w-[130px]"
                  value={newMilestoneDate}
                  onChange={(e) => setNewMilestoneDate(e.target.value)}
                />
                <button
                  onClick={() => newMilestone.trim() && addMilestone.mutate()}
                  disabled={addMilestone.isPending || !newMilestone.trim()}
                  className="btn-ghost h-8 px-2"
                >
                  <Plus size={14} />
                </button>
              </div>
            </div>

            {/* 项目任务 */}
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-[13px] font-medium text-slate-700">
                  项目任务
                  <span className="text-slate-500 font-normal ml-1">{data.tasks.length}</span>
                </span>
                <span className="text-[11px] text-slate-500">长期目标不会自动排进日历</span>
              </div>

              <div className="flex gap-1.5 mb-2">
                <input
                  className="input-sm flex-1"
                  placeholder="在这项目下加个具体任务…"
                  value={newTask}
                  onChange={(e) => setNewTask(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && newTask.trim()) addTask.mutate();
                  }}
                />
                <select
                  className="input-sm w-[120px]"
                  value={taskMilestone}
                  onChange={(e) => setTaskMilestone(e.target.value)}
                >
                  <option value="">不挂阶段</option>
                  {data.milestones.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
                <button
                  onClick={() => newTask.trim() && addTask.mutate()}
                  disabled={addTask.isPending || !newTask.trim()}
                  className="btn-ghost h-8 px-2"
                >
                  <Plus size={14} />
                </button>
              </div>

              {data.tasks.length === 0 ? (
                <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50/60 px-3 py-4 text-center text-[12px] text-slate-500">
                  还没有任务。把目标拆成能在一两个小时内做完的具体动作。
                </div>
              ) : (
                <div className="space-y-[1px]">
                  {[...openTasks, ...doneTasks].map((t) => (
                    <div
                      key={t.id}
                      className="group flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-50"
                    >
                      <button
                        onClick={() => t.status !== "done" && completeTask.mutate(t.id)}
                        className={
                          "w-[16px] h-[16px] rounded-full border flex items-center justify-center shrink-0 " +
                          (t.status === "done"
                            ? "bg-emerald-500 border-emerald-500 text-white"
                            : "border-slate-300 hover:border-emerald-400 text-transparent")
                        }
                        title={t.status === "done" ? "已完成" : "标记完成"}
                      >
                        <Check size={10} />
                      </button>
                      <span
                        className={
                          "text-[13px] flex-1 min-w-0 truncate " +
                          (t.status === "done" ? "text-slate-500 line-through" : "text-slate-700")
                        }
                      >
                        {t.title}
                      </span>
                      {t.milestone_id && (
                        <span className="text-[11px] text-slate-500 shrink-0">
                          {data.milestones.find((m) => m.id === t.milestone_id)?.name}
                        </span>
                      )}
                      {t.due_date && (
                        <span className={"text-[11px] shrink-0 " + (t.is_overdue ? "text-rose-500" : "text-slate-500")}>
                          {formatDue(t.due_date, false)}
                        </span>
                      )}
                      <span
                        className={
                          "badge shrink-0 " + (STATUS_META[t.status]?.chip || "bg-slate-100 text-slate-500")
                        }
                      >
                        {STATUS_META[t.status]?.label}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 关键日期 */}
            {data.key_dates.length > 0 && (
              <div>
                <div className="flex items-center gap-1.5 mb-1.5">
                  <CalendarClock size={13} className="text-slate-500" />
                  <span className="text-[13px] font-medium text-slate-700">关键日期</span>
                </div>
                <div className="space-y-[3px]">
                  {data.key_dates.slice(0, 12).map((k, i) => (
                    <div key={i} className="flex items-center gap-2 text-[12px]">
                      <span className="text-slate-500 tabular-nums w-[74px] shrink-0">{k.date}</span>
                      {k.kind === "milestone" ? (
                        <Flag size={11} className="text-indigo-400 shrink-0" />
                      ) : (
                        <ChevronRight size={11} className="text-slate-500 shrink-0" />
                      )}
                      <span className={"truncate " + (k.is_done ? "text-slate-500 line-through" : "text-slate-600")}>
                        {k.title}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* 节奏 */}
            {data.weekly_load.length > 0 && (
              <div>
                <div className="text-[13px] font-medium text-slate-700 mb-1.5">未来几周的负荷</div>
                <div className="space-y-1">
                  {data.weekly_load.slice(0, 5).map((w) => (
                    <div key={w.week_start} className="flex items-center gap-2">
                      <span className="text-[11px] text-slate-500 w-16 shrink-0">{w.week_start} 周</span>
                      <div className="flex-1 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-indigo-400"
                          style={{ width: Math.min((w.minutes / 600) * 100, 100) + "%" }}
                        />
                      </div>
                      <span className="text-[11px] text-slate-500 tabular-nums w-[92px] text-right">
                        {w.task_count} 项 · {formatMinutes(w.minutes) || "0 分"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="pt-1">
              <button
                onClick={() => (confirmDelete ? removeProject.mutate() : setConfirmDelete(true))}
                className={
                  "h-8 px-2.5 rounded-lg text-[12px] flex items-center gap-1.5 " +
                  (confirmDelete ? "bg-rose-600 text-white" : "text-rose-600 hover:bg-rose-50")
                }
              >
                <Trash2 size={13} />
                {confirmDelete ? "确认删除项目？（任务会保留）" : "删除项目"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
