import React, { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Target, X } from "lucide-react";
import { api, Domain } from "../../lib/api";
import { useToast } from "../Toast";

export type ProjectFormValues = {
  name: string;
  domain_id: string;
  goal: string;
  description: string;
  start_date: string;
  due_date: string;
  status: string;
};

export function emptyProjectForm(): ProjectFormValues {
  return { name: "", domain_id: "", goal: "", description: "", start_date: "", due_date: "", status: "active" };
}

/** 新建项目：只问最必要的几项，其余可以以后再补。 */
export default function ProjectCreate(props: {
  open: boolean;
  domains: Domain[];
  onClose: () => void;
  onCreated: (id: string) => void;
}) {
  const toast = useToast();
  const qc = useQueryClient();
  const [form, setForm] = useState<ProjectFormValues>(emptyProjectForm());

  useEffect(() => {
    if (props.open) setForm(emptyProjectForm());
  }, [props.open]);

  const create = useMutation({
    mutationFn: () =>
      api.post<{ id: string }>("/projects", {
        name: form.name.trim(),
        domain_id: form.domain_id || null,
        goal: form.goal.trim() || null,
        description: form.description.trim() || null,
        start_date: form.start_date || null,
        due_date: form.due_date || null,
        status: form.status,
      }),
    onSuccess: (data) => {
      toast.success("项目已创建，接下来拆阶段");
      qc.invalidateQueries({ queryKey: ["projects"] });
      props.onCreated(data.id);
    },
    onError: (e) => toast.error((e as Error).message),
  });

  if (!props.open) return null;

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px]" onClick={props.onClose} />
      <div className="relative w-full sm:w-[420px] h-full bg-white shadow-2xl flex flex-col animate-in">
        <div className="h-12 shrink-0 px-4 flex items-center gap-2 border-b border-[#e0e0e0]">
          <Target size={15} className="text-slate-500" />
          <span className="text-[13px] font-medium text-slate-700">新建项目</span>
          <div className="flex-1" />
          <button
            onClick={props.onClose}
            className="w-8 h-8 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 flex items-center justify-center"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3.5">
          <label className="block">
            <span className="label">项目名称</span>
            <input
              className="input"
              value={form.name}
              autoFocus
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="例：英语 HR 主题分享考核"
            />
          </label>

          <label className="block">
            <span className="label">目标成果</span>
            <textarea
              className="input min-h-[64px] resize-y"
              value={form.goal}
              onChange={(e) => setForm({ ...form, goal: e.target.value })}
              placeholder="做完之后，具体达成什么？例：能脱稿讲 15 分钟并通过考核"
            />
          </label>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="block">
              <span className="label">所属领域</span>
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
                <option value="active">进行中</option>
                <option value="paused">已暂停</option>
                <option value="completed">已完成</option>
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
            <span className="label">补充说明</span>
            <textarea
              className="input min-h-[56px] resize-y"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="可选"
            />
          </label>

          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[12px] text-slate-500 leading-relaxed">
            项目建好后，先拆 3–6 个阶段。长期目标不会自动变成每日任务，是否排进日历由你决定。
          </div>
        </div>

        <div className="shrink-0 px-4 py-3 border-t border-[#e0e0e0] flex justify-end gap-2">
          <button onClick={props.onClose} className="btn-ghost h-8">
            取消
          </button>
          <button
            onClick={() => create.mutate()}
            disabled={create.isPending || !form.name.trim()}
            className="btn-primary h-8"
          >
            {create.isPending && <Loader2 size={13} className="animate-spin" />} 创建项目
          </button>
        </div>
      </div>
    </div>
  );
}
