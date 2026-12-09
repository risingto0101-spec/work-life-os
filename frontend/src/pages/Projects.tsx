import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, ChevronRight, Flag, Loader2, Plus, Target } from "lucide-react";
import { api, Domain, Project } from "../lib/api";
import { Card, EmptyState, PageHeader, Skeleton } from "../components/ui";
import ProjectCreate from "../components/projects/ProjectCreate";
import ProjectDrawer from "../components/projects/ProjectDrawer";

type Filter = "all" | "active" | "paused" | "completed" | "archived";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "全部" },
  { key: "active", label: "进行中" },
  { key: "paused", label: "已暂停" },
  { key: "completed", label: "已完成" },
  { key: "archived", label: "已归档" },
];

export default function ProjectsPage() {
  const [filter, setFilter] = useState<Filter>("all");
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);

  const params = new URLSearchParams();
  params.set("include_archived", "true");
  if (filter !== "all") params.set("status", filter);

  const projects = useQuery({
    queryKey: ["projects", filter],
    queryFn: () => api.get<Project[]>("/projects?" + params.toString()),
  });
  const domains = useQuery({ queryKey: ["domains"], queryFn: () => api.get<Domain[]>("/domains") });

  const list = projects.data || [];
  const activeCount = list.filter((p) => p.status === "active").length;
  const totalMinutes = list.reduce((sum, p) => sum + (p.progress.total_minutes || 0), 0);

  return (
    <div className="animate-in">
      <PageHeader
        title="项目与目标"
        description="长期目标不会自动变成每日任务。先拆阶段，再拆任务，进度由真实完成情况算出。"
        actions={
          <button className="btn-primary h-8" onClick={() => setCreating(true)}>
            <Plus size={14} /> 新建项目
          </button>
        }
      />

      <div className="flex flex-wrap items-center gap-2 mb-3.5">
        <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              onClick={() => setFilter(f.key)}
              className={
                "h-7 px-3 rounded-md text-[12px] font-medium transition " +
                (filter === f.key ? "bg-white text-slate-800 shadow-sm" : "text-slate-700 hover:text-slate-900")
              }
            >
              {f.label}
            </button>
          ))}
        </div>
        <span className="text-[12px] text-slate-500">
          进行中 {activeCount} 个 · 共 {list.length} 个
          {totalMinutes > 0 && " · 预计投入 " + Math.round(totalMinutes / 60) + " 小时"}
        </span>
      </div>

      {projects.isLoading ? (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3.5">
          {[0, 1, 2].map((i) => (
            <Card key={i}>
              <Skeleton className="h-5 w-32" />
              <Skeleton className="h-2 w-full mt-3" />
              <Skeleton className="h-3 w-24 mt-3" />
            </Card>
          ))}
        </div>
      ) : list.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Target size={18} />}
            title={filter === "all" ? "还没有项目" : "这个状态下没有项目"}
            description="项目用来装那些「要做几周、分几个阶段」的事。比如英语考核、招聘自动化上线。日常零碎的事放任务里就行。"
            action={
              <button className="btn-primary h-8" onClick={() => setCreating(true)}>
                <Plus size={14} /> 建第一个项目
              </button>
            }
          />
        </Card>
      ) : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3.5">
          {list.map((p) => (
            <ProjectCard key={p.id} project={p} onOpen={() => setOpenId(p.id)} />
          ))}
        </div>
      )}

      <ProjectCreate
        open={creating}
        domains={domains.data || []}
        onClose={() => setCreating(false)}
        onCreated={(id) => {
          setCreating(false);
          setOpenId(id);
          projects.refetch();
        }}
      />

      <ProjectDrawer
        projectId={openId}
        domains={domains.data || []}
        onClose={() => setOpenId(null)}
        onChanged={() => projects.refetch()}
      />
    </div>
  );
}

function ProjectCard(props: { project: Project; onOpen: () => void }) {
  const p = props.project;
  const done = p.progress.task_done;
  const total = p.progress.task_total;
  return (
    <Card className="cursor-pointer hover:shadow-md transition-shadow group" pad={false}>
      <div className="p-4" onClick={props.onOpen}>
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-semibold text-slate-900 leading-snug line-clamp-2">{p.name}</div>
            <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
              <span className="badge" style={{ backgroundColor: p.status_color + "18", color: p.status_color }}>
                {p.status_label}
              </span>
              {p.domain_name && (
                <span className="text-[11px] text-slate-500 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: p.domain_color || "#8d8d8d" }} />
                  {p.domain_name}
                </span>
              )}
            </div>
          </div>
          <span className="text-[15px] font-semibold text-slate-800 tabular-nums shrink-0">{p.percent}%</span>
        </div>

        <div className="mt-2.5 h-1.5 rounded-full bg-slate-100 overflow-hidden">
          <div
            className="h-full rounded-full bg-indigo-500 transition-all"
            style={{ width: Math.min(p.percent, 100) + "%" }}
          />
        </div>

        <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
          <span>
            {total > 0 ? done + " / " + total + " 个任务" : "还没拆任务"}
            {p.milestone_total > 0 && (
              <span className="text-slate-500">
                {" · 阶段 "}
                {p.milestone_done}/{p.milestone_total}
              </span>
            )}
          </span>
          {p.status === "completed" ? (
            <span className="text-emerald-600">已完成</span>
          ) : p.status === "archived" ? (
            <span className="text-slate-500">已归档</span>
          ) : p.due_date ? (
            <span className={p.is_overdue ? "text-rose-600" : "text-slate-500"}>
              {p.is_overdue ? "已超期 " + Math.abs(p.days_left || 0) + " 天" : "剩 " + (p.days_left ?? 0) + " 天"}
            </span>
          ) : null}
        </div>

        {p.next_milestone ? (
          <div className="mt-2.5 flex items-center gap-1.5 rounded-lg bg-slate-50 px-2 py-1.5">
            <Flag size={11} className="text-indigo-400 shrink-0" />
            <span className="text-[12px] text-slate-600 truncate flex-1">{p.next_milestone.name}</span>
            {p.next_milestone.due_date && (
              <span className="text-[11px] text-slate-500 shrink-0">
                {p.next_milestone.days_left !== null && p.next_milestone.days_left >= 0
                  ? "剩 " + p.next_milestone.days_left + " 天"
                  : "逾期"}
              </span>
            )}
          </div>
        ) : p.overdue_tasks > 0 ? (
          <div className="mt-2.5 flex items-center gap-1.5 text-[12px] text-rose-600">
            <CalendarClock size={11} /> {p.overdue_tasks} 个任务已逾期
          </div>
        ) : null}
      </div>
    </Card>
  );
}
