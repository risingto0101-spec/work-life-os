import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  ArrowLeftRight,
  CheckSquare,
  Columns3,
  Grid2x2,
  Inbox,
  ListChecks,
  Loader2,
  Plus,
  Search,
  X,
} from "lucide-react";
import {
  api,
  Domain,
  ProjectOption,
  Quadrant,
  Space,
  Task,
  TaskStats,
  TaskStatus,
} from "../lib/api";
import { useSpace } from "../lib/space";
import { BUCKET_LABEL, PRIORITY_META, dateToLocalInput, groupByBucket } from "../lib/tasks";
import { Card, EmptyState, PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import { TaskRow } from "../components/tasks/TaskItem";
import TaskBoard from "../components/tasks/TaskBoard";
import TaskMatrix from "../components/tasks/TaskMatrix";
import TaskDrawer from "../components/tasks/TaskDrawer";
import MigrateDialog from "../components/tasks/MigrateDialog";

type ViewMode = "list" | "board" | "matrix";
type StatusFilter = "open" | "all" | TaskStatus;
type DueFilter = "" | "overdue" | "today" | "week";

const VIEW_KEY = "worklifeos.tasks.view";

function errText(e: unknown) {
  return (e as { message?: string })?.message || "操作失败，请重试";
}

export default function Tasks() {
  const toast = useToast();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();

  const [view, setView] = useState<ViewMode>(() => {
    const saved = window.localStorage.getItem(VIEW_KEY);
    return saved === "board" || saved === "matrix" ? saved : "list";
  });
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("open");
  const [domainFilter, setDomainFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [dueFilter, setDueFilter] = useState<DueFilter>("");
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [quick, setQuick] = useState("");
  const [drawer, setDrawer] = useState<
    { kind: "edit"; id: string } | { kind: "create"; status?: TaskStatus; quadrant?: string | null } | null
  >(null);

  // 批量迁移：进入选择模式后行首变成勾选框，避免和「完成」圆点打架
  const { space } = useSpace();
  const targetSpace: Space = space === "life" ? "work" : "life";
  const [selectMode, setSelectMode] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [migrateOpen, setMigrateOpen] = useState(false);

  function toggleSelect(id: string) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : prev.concat(id)));
  }

  function exitSelect() {
    setSelectMode(false);
    setSelected([]);
  }

  useEffect(() => {
    const t = window.setTimeout(() => setDebounced(search.trim()), 280);
    return () => window.clearTimeout(t);
  }, [search]);

  useEffect(() => {
    window.localStorage.setItem(VIEW_KEY, view);
  }, [view]);

  // 从其他页面带 ?new=1 过来时直接打开新建
  useEffect(() => {
    if (params.get("new") === "1") {
      setDrawer({ kind: "create" });
      params.delete("new");
      setParams(params, { replace: true });
    }
  }, [params, setParams]);

  const statusParam =
    statusFilter === "open"
      ? "inbox,todo,in_progress,deferred"
      : statusFilter === "all"
      ? ""
      : statusFilter;

  const queryString = useMemo(() => {
    const qs: string[] = [];
    if (statusParam) qs.push("status=" + encodeURIComponent(statusParam));
    if (domainFilter) qs.push("domain_id=" + encodeURIComponent(domainFilter));
    if (priorityFilter) qs.push("priority=" + encodeURIComponent(priorityFilter));
    if (dueFilter === "overdue") qs.push("overdue=true");
    if (dueFilter === "today") {
      const start = new Date();
      start.setHours(0, 0, 0, 0);
      qs.push("due_after=" + encodeURIComponent(dateToLocalInput(start, true)));
      const end = new Date(start);
      end.setDate(end.getDate() + 1);
      qs.push("due_before=" + encodeURIComponent(dateToLocalInput(end, true)));
    }
    if (dueFilter === "week") {
      const end = new Date();
      end.setHours(23, 59, 59, 0);
      end.setDate(end.getDate() + (7 - end.getDay()));
      qs.push("due_before=" + encodeURIComponent(dateToLocalInput(end, true)));
    }
    if (debounced) qs.push("q=" + encodeURIComponent(debounced));
    qs.push("sort=smart");
    return qs.join("&");
  }, [statusParam, domainFilter, priorityFilter, dueFilter, debounced]);

  const tasksQuery = useQuery({
    queryKey: ["tasks", queryString],
    queryFn: () => api.get<{ items: Task[]; total: number }>("/tasks?" + queryString),
  });

  const statsQuery = useQuery({
    queryKey: ["task-stats"],
    queryFn: () => api.get<TaskStats>("/tasks/stats"),
  });

  const domainsQuery = useQuery({
    queryKey: ["domains"],
    queryFn: () => api.get<Domain[]>("/domains"),
  });

  const projectsQuery = useQuery({
    queryKey: ["project-options"],
    queryFn: () => api.get<ProjectOption[]>("/projects"),
  });

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<{ planning: { max_core_tasks: number } }>("/settings"),
  });

  function refreshAll() {
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["task-stats"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  }

  const quickAdd = useMutation({
    mutationFn: (title: string) => api.post<Task>("/tasks", { title }),
    onSuccess: (t) => {
      setQuick("");
      refreshAll();
      toast.success("已存进「待整理」：" + t.title);
    },
    onError: (e) => toast.error(errText(e)),
  });

  const patch = useMutation({
    mutationFn: (p: { id: string; body: Record<string, unknown> }) => api.put<Task>("/tasks/" + p.id, p.body),
    onSuccess: () => refreshAll(),
    onError: (e) => toast.error(errText(e)),
  });

  const complete = useMutation({
    mutationFn: (id: string) => api.post<Task>("/tasks/" + id + "/complete", {}),
    onSuccess: () => {
      refreshAll();
      toast.success("完成了");
    },
    onError: (e) => toast.error(errText(e)),
  });

  const start = useMutation({
    mutationFn: (id: string) => api.post<Task>("/tasks/" + id + "/start", {}),
    onSuccess: () => refreshAll(),
    onError: (e) => toast.error(errText(e)),
  });

  const reopen = useMutation({
    mutationFn: (id: string) => api.post<Task>("/tasks/" + id + "/reopen", {}),
    onSuccess: () => refreshAll(),
    onError: (e) => toast.error(errText(e)),
  });

  const stats = statsQuery.data;
  const tasks = tasksQuery.data?.items || [];
  const domains = domainsQuery.data || [];
  const maxCore = settingsQuery.data?.planning.max_core_tasks || 3;

  const chips: { key: StatusFilter; label: string; count?: number }[] = [
    { key: "open", label: "未完成", count: stats?.open_total },
    { key: "inbox", label: "待整理", count: stats?.by_status.inbox },
    { key: "todo", label: "待处理", count: stats?.by_status.todo },
    { key: "in_progress", label: "进行中", count: stats?.by_status.in_progress },
    { key: "deferred", label: "已延期", count: stats?.by_status.deferred },
    { key: "done", label: "已完成", count: stats?.by_status.done },
  ];

  const hasFilter = !!(domainFilter || priorityFilter || dueFilter || debounced);

  // 看板视图里「列」本身就是状态，因此列集合跟着状态筛选走，避免出现永远空着的列
  const boardColumns: TaskStatus[] =
    statusFilter === "all"
      ? ["inbox", "todo", "in_progress", "deferred", "done"]
      : statusFilter === "open"
      ? ["inbox", "todo", "in_progress", "deferred"]
      : [statusFilter];

  return (
    <div className="animate-in">
      <PageHeader
        title="任务"
        description="先记下来，再决定什么时候做。所有改动立即存进本机数据库。"
        actions={
          <>
            <ViewSwitch view={view} onChange={setView} />
            {view === "list" && (
              <button
                className={selectMode ? "btn-ghost" : "btn-quiet"}
                onClick={() => (selectMode ? exitSelect() : setSelectMode(true))}
                title="勾选多条任务，一次性搬到另一个空间"
              >
                <CheckSquare size={14} /> {selectMode ? "退出选择" : "批量迁移"}
              </button>
            )}
            <button className="btn-primary" onClick={() => setDrawer({ kind: "create" })}>
              <Plus size={14} /> 新建
            </button>
          </>
        }
      />

      {/* 快速记录 */}
      <div className="card p-2 flex items-center gap-2">
        <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-500 flex items-center justify-center shrink-0">
          <Inbox size={15} />
        </div>
        <input
          value={quick}
          onChange={(e) => setQuick(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && quick.trim()) quickAdd.mutate(quick.trim());
          }}
          placeholder="想到什么就写一句，回车记下来…"
          className="flex-1 min-w-0 h-9 bg-transparent outline-none text-[14px] placeholder:text-slate-500"
        />
        <button
          className="btn-primary h-8 px-3 shrink-0"
          disabled={!quick.trim() || quickAdd.isPending}
          onClick={() => quick.trim() && quickAdd.mutate(quick.trim())}
        >
          {quickAdd.isPending ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
          记下
        </button>
      </div>

      {/* 状态筛选 */}
      <div className="mt-3 flex items-center gap-1 overflow-x-auto pb-1 -mb-1">
        {chips.map((c) => {
          const active = statusFilter === c.key;
          return (
            <button
              key={c.key}
              onClick={() => setStatusFilter(c.key)}
              className={
                "shrink-0 inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg text-[13px] transition " +
                (active ? "bg-slate-900 text-white font-medium" : "text-slate-500 hover:bg-slate-100 hover:text-slate-700")
              }
            >
              {c.label}
              {c.count !== undefined && (
                <span className={"tabular-nums " + (active ? "text-slate-300" : "text-slate-600")}>{c.count}</span>
              )}
            </button>
          );
        })}
        <button
          onClick={() => setStatusFilter("all")}
          className={
            "shrink-0 h-8 px-2.5 rounded-lg text-[13px] transition " +
            (statusFilter === "all" ? "bg-slate-900 text-white font-medium" : "text-slate-500 hover:bg-slate-100 hover:text-slate-600")
          }
        >
          全部
        </button>
      </div>

      {/* 其他筛选 */}
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜标题或描述"
            className="input h-8 pl-7 w-[164px] text-[13px]"
          />
        </div>
        <select className="input h-8 w-auto text-[13px]" value={domainFilter} onChange={(e) => setDomainFilter(e.target.value)}>
          <option value="">全部领域</option>
          {domains.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
        <select className="input h-8 w-auto text-[13px]" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
          <option value="">全部优先级</option>
          {Object.keys(PRIORITY_META).map((p) => (
            <option key={p} value={p}>
              {PRIORITY_META[p].label}
            </option>
          ))}
        </select>
        <select
          className="input h-8 w-auto text-[13px]"
          value={dueFilter}
          onChange={(e) => setDueFilter(e.target.value as DueFilter)}
        >
          <option value="">全部时间</option>
          <option value="overdue">已逾期</option>
          <option value="today">今天到期</option>
          <option value="week">本周内到期</option>
        </select>
        {hasFilter && (
          <button
            className="btn-quiet h-8 text-[13px] px-2"
            onClick={() => {
              setDomainFilter("");
              setPriorityFilter("");
              setDueFilter("");
              setSearch("");
            }}
          >
            <X size={13} /> 清空筛选
          </button>
        )}
        <div className="flex-1" />
        <span className="text-[12px] text-slate-500 tabular-nums">
          {tasksQuery.isFetching ? "加载中…" : "共 " + (tasksQuery.data?.total ?? 0) + " 项"}
        </span>
      </div>

      {/* 过载提示 */}
      {stats?.core_overload && statusFilter !== "done" && (
        <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-[12px] text-amber-800 leading-relaxed">
          今天到期 {stats.today_due} 项、进行中 {stats.by_status.in_progress} 项，已经超过你设定的「每天最多 {maxCore} 件核心任务」。
          多出来的建议先放进「待处理」或延期，别硬塞进今天。
        </div>
      )}

      {/* 内容 */}
      <div className={view === "list" ? "mt-3" : "mt-4"}>
        {tasksQuery.isLoading ? (
          <Card>
            <div className="py-12 text-center text-[13px] text-slate-500">读取任务…</div>
          </Card>
        ) : !tasks.length ? (
          <Card>
            <EmptyState
              icon={<ListChecks size={19} />}
              title={hasFilter || statusFilter !== "open" ? "这个筛选条件下没有任务" : "还没有任务"}
              description={
                hasFilter || statusFilter !== "open"
                  ? "换一个筛选条件看看，或者清空筛选。"
                  : "在上面输入框写一句要做的事，回车就存进「待整理」。整理时再补充时间、领域和优先级。"
              }
              action={
                <button className="btn-ghost" onClick={() => setDrawer({ kind: "create" })}>
                  <Plus size={14} /> 新建任务
                </button>
              }
            />
          </Card>
        ) : view === "list" ? (
          <ListView
            tasks={tasks}
            onOpen={(t) => setDrawer({ kind: "edit", id: t.id })}
            onToggleDone={(t) => (t.status === "done" ? reopen.mutate(t.id) : complete.mutate(t.id))}
            onStart={(t) => start.mutate(t.id)}
            onReopen={(t) => reopen.mutate(t.id)}
            showBucket={statusFilter === "open" || statusFilter === "all" || statusFilter === "inbox"}
            selectable={selectMode}
            selected={selected}
            onSelect={toggleSelect}
          />
        ) : view === "board" ? (
          <TaskBoard
            tasks={tasks}
            columns={boardColumns}
            onOpen={(t) => setDrawer({ kind: "edit", id: t.id })}
            onMove={(t, status) => patch.mutate({ id: t.id, body: { status } })}
            onCreateIn={(status) =>
              setDrawer({ kind: "create", status: status === "done" || status === "cancelled" ? "todo" : status })
            }
          />
        ) : (
          <TaskMatrix
            tasks={tasks}
            onOpen={(t) => setDrawer({ kind: "edit", id: t.id })}
            onAssign={(t, q) => patch.mutate({ id: t.id, body: { quadrant: q } })}
          />
        )}
      </div>

      {view === "list" && tasks.length > 0 && (
        <p className="mt-3 text-[12px] text-slate-500 leading-relaxed">
          提示：点任务行打开详情，可加子任务、记实际耗时、延期。看板视图支持拖拽改状态，四象限视图支持拖拽判断优先级。
        </p>
      )}

      {selectMode && (
        <div className="sticky bottom-3 z-20 mt-3">
          <div className="mx-auto max-w-2xl card px-3 py-2 flex items-center gap-2 shadow-lg">
            <span className="text-[13px] text-slate-700 tabular-nums shrink-0">
              已选 {selected.length} 项
            </span>
            <button
              className="btn-quiet h-8 text-[12px] px-2"
              onClick={() => setSelected(tasks.map((t) => t.id))}
            >
              全选本页
            </button>
            {selected.length > 0 && (
              <button className="btn-quiet h-8 text-[12px] px-2" onClick={() => setSelected([])}>
                清空
              </button>
            )}
            <div className="flex-1" />
            <button
              className="btn-primary h-8"
              disabled={selected.length === 0}
              onClick={() => setMigrateOpen(true)}
            >
              <ArrowLeftRight size={13} /> 迁移到 {targetSpace === "work" ? "WorkOS" : "LifeOS"}
            </button>
          </div>
        </div>
      )}

      {migrateOpen && selected.length > 0 && (
        <MigrateDialog
          ids={selected}
          targetSpace={targetSpace}
          onClose={() => {
            setMigrateOpen(false);
            exitSelect();
          }}
          onDone={() => {
            refreshAll();
            // 迁完这些任务已经不在当前空间了，留着选中状态会让人误以为还能再迁一次
            setSelected([]);
          }}
        />
      )}

      <TaskDrawer
        mode={drawer}
        domains={domains}
        projects={projectsQuery.data || []}
        onClose={() => setDrawer(null)}
        onChanged={refreshAll}
      />
    </div>
  );
}

function ViewSwitch(props: { view: ViewMode; onChange: (v: ViewMode) => void }) {
  const items: { key: ViewMode; label: string; icon: React.ReactNode }[] = [
    { key: "list", label: "列表", icon: <ListChecks size={13} /> },
    { key: "board", label: "看板", icon: <Columns3 size={13} /> },
    { key: "matrix", label: "四象限", icon: <Grid2x2 size={13} /> },
  ];
  return (
    <div className="flex items-center gap-0.5 p-0.5 rounded-lg bg-slate-100">
      {items.map((it) => (
        <button
          key={it.key}
          onClick={() => props.onChange(it.key)}
          className={
            "inline-flex items-center gap-1 h-7 px-2 rounded-md text-[12px] transition " +
            (props.view === it.key ? "bg-white text-slate-800 shadow-sm font-medium" : "text-slate-700 hover:text-slate-900")
          }
        >
          {it.icon}
          <span className="hidden sm:inline">{it.label}</span>
        </button>
      ))}
    </div>
  );
}

function ListView(props: {
  tasks: Task[];
  onOpen: (t: Task) => void;
  onToggleDone: (t: Task) => void;
  onStart: (t: Task) => void;
  onReopen: (t: Task) => void;
  showBucket: boolean;
  selectable: boolean;
  selected: string[];
  onSelect: (id: string) => void;
}) {
  const groups = useMemo(() => groupByBucket(props.tasks), [props.tasks]);

  const row = (t: Task) => (
    <TaskRow
      key={t.id}
      task={t}
      onOpen={() => props.onOpen(t)}
      onToggleDone={() => props.onToggleDone(t)}
      onStart={() => props.onStart(t)}
      onReopen={() => props.onReopen(t)}
      selectable={props.selectable}
      selected={props.selected.includes(t.id)}
      onSelect={() => props.onSelect(t.id)}
    />
  );

  if (!props.showBucket) {
    return (
      <Card pad={false}>
        <div className="p-1.5">{props.tasks.map(row)}</div>
      </Card>
    );
  }

  return (
    <div className="space-y-3">
      {groups.map((g) => (
        <Card key={g.key} pad={false}>
          <div className="flex items-center gap-2 px-3.5 pt-3 pb-1">
            <span
              className={
                "text-[12px] font-medium tracking-wide " +
                (g.key === "overdue" ? "text-rose-600" : g.key === "today" ? "text-amber-700" : "text-slate-700")
              }
            >
              {BUCKET_LABEL[g.key] || g.label}
            </span>
            <span className="text-[11px] text-slate-600 tabular-nums">{g.items.length}</span>
            <div className="flex-1 h-px bg-slate-200" />
          </div>
          <div className="p-1.5">{g.items.map(row)}</div>
        </Card>
      ))}
    </div>
  );
}
