import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlarmClock,
  ArrowRight,
  Check,
  CheckCircle2,
  Circle,
  Clock,
  Database,
  HardDrive,
  Inbox,
  Layers,
  Loader2,
  Plus,
  Sparkles,
  Sun,
} from "lucide-react";
import { api, DashboardSummary, SystemInfo, Task } from "../lib/api";
import { ROADMAP, nextPhaseIndex } from "../lib/roadmap";
import { Badge, Card, PageHeader, SectionTitle, Skeleton } from "../components/ui";
import { useToast } from "../components/Toast";
import { DueText, PriorityChip } from "../components/tasks/TaskItem";
import { STATUS_META } from "../lib/tasks";

function bytes(n: number) {
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
  return (n / 1024 / 1024).toFixed(2) + " MB";
}

const TIMELINE_ROWS = [
  { key: "wake", label: "起床", tone: "#9a7a3b" },
  { key: "leave_home", label: "出门", tone: "#0f62fe" },
  { key: "arrive_office", label: "到公司", tone: "#0f62fe" },
  { key: "breakfast_end", label: "早餐结束", tone: "#8d8d8d" },
  { key: "lunch_start", label: "午休开始", tone: "#507a67" },
  { key: "lunch_end", label: "下午工作", tone: "#0f62fe" },
  { key: "work_end", label: "下班 / 收尾", tone: "#262626" },
  { key: "home_arrive", label: "到家", tone: "#262626" },
  { key: "dinner_end", label: "晚餐结束", tone: "#7d632f" },
  { key: "wash_before", label: "洗漱", tone: "#6f6f6f" },
];

const NEXT = nextPhaseIndex();

export default function Dashboard() {
  const toast = useToast();
  const qc = useQueryClient();
  const [quick, setQuick] = React.useState("");

  const summary = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<DashboardSummary>("/dashboard/summary"),
  });
  const info = useQuery({
    queryKey: ["system-info"],
    queryFn: () => api.get<SystemInfo>("/system/info"),
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["task-stats"] });
  };

  const template = useMutation({
    mutationFn: () => {
      const today = new Date();
      const key =
        today.getFullYear() +
        "-" +
        String(today.getMonth() + 1).padStart(2, "0") +
        "-" +
        String(today.getDate()).padStart(2, "0");
      return api.post<{ message: string }>("/calendar/template", { start_date: key, end_date: key });
    },
    onSuccess: (data) => {
      toast.success(data.message);
      refresh();
      qc.invalidateQueries({ queryKey: ["calendar"] });
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const quickAdd = useMutation({
    mutationFn: (title: string) => api.post<Task>("/tasks", { title }),
    onSuccess: () => {
      setQuick("");
      refresh();
      toast.success("已存进「待整理」");
    },
    onError: (e) => toast.error((e as { message?: string })?.message || "添加失败"),
  });

  const done = useMutation({
    mutationFn: (id: string) => api.post<Task>("/tasks/" + id + "/complete", {}),
    onSuccess: () => {
      refresh();
      toast.success("完成了");
    },
    onError: (e) => toast.error((e as { message?: string })?.message || "操作失败"),
  });

  const s = summary.data;
  const hour = new Date().getHours();
  const greeting = hour < 6 ? "夜深了" : hour < 11 ? "早上好" : hour < 13 ? "中午好" : hour < 18 ? "下午好" : "晚上好";

  return (
    <div className="animate-in">
      <PageHeader
        title={s ? greeting + "，" + s.greeting_name : greeting}
        description="打开就知道今天该做什么。任务可以随手记、随时改，所有改动都直接存进本机数据库。"
        actions={
          <>
            <Link to="/tasks" className="btn-ghost">
              全部任务 <ArrowRight size={14} />
            </Link>
            <Link to="/settings" className="btn-ghost">
              设置 <ArrowRight size={14} />
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* 主区 */}
        <div className="lg:col-span-2 space-y-4">
          <Card className="relative overflow-hidden" pad={false}>
                        <div className="relative p-5">
              <div className="flex items-center gap-2 text-[12px] text-slate-500">
                {s ? (
                  <>
                    <span>{s.today}</span>
                    <span className="w-1 h-1 rounded-full bg-slate-300" />
                    <span>{s.weekday}</span>
                    <Badge tone={s.is_workday ? "indigo" : "green"}>{s.is_workday ? "工作日" : "休息日"}</Badge>
                  </>
                ) : (
                  <Skeleton className="h-3.5 w-40" />
                )}
              </div>

              <div className="mt-3 flex flex-wrap items-end gap-x-6 gap-y-2">
                <div>
                  <div className="text-[12px] text-slate-500 flex items-center gap-1.5">
                    <Sun size={13} className="text-amber-500" /> 今日关键时间
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[13px] text-slate-700 tabular-nums">
                    <span className="whitespace-nowrap">
                      <span className="text-slate-500 mr-1">起床</span>
                      {s?.schedule.wake || "--:--"}
                    </span>
                    <span className="whitespace-nowrap">
                      <span className="text-slate-500 mr-1">下班</span>
                      {s?.schedule.work_end || "--:--"}
                    </span>
                    <span className="whitespace-nowrap">
                      <span className="text-slate-500 mr-1">晚餐</span>
                      {s?.schedule.dinner_end || "--:--"}
                    </span>
                    <span className="whitespace-nowrap">
                      <span className="text-slate-500 mr-1">洗漱</span>
                      {s?.schedule.wash_before || "--:--"}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </Card>

          <div className="grid grid-cols-3 gap-3">
            <MetricCard
              label="待整理"
              value={s ? s.counts.inbox : undefined}
              unit="项"
              icon={<Inbox size={15} />}
              href="/tasks"
            />
            <MetricCard
              label="今天到期"
              value={s ? s.counts.today_due : undefined}
              unit="项"
              icon={<AlarmClock size={15} />}
              tone="#9a7a3b"
              href="/tasks"
            />
            <MetricCard
              label="已逾期"
              value={s ? s.counts.overdue : undefined}
              unit="项"
              icon={<Clock size={15} />}
              tone={s && s.counts.overdue > 0 ? "#8b4239" : undefined}
              href="/tasks"
            />
          </div>

          {s?.core_overload && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-[12px] text-amber-800 leading-relaxed">
              今天到期 {s.counts.today_due} 项，超过你设定的「每天最多 {s.planning.max_core_tasks} 件核心任务」。
              建议把不紧急的挪到「待处理」或延期，别硬塞进今天。
            </div>
          )}

          <Card>
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-baseline gap-2">
                <h2 className="text-[14px] font-semibold text-slate-800">今日任务</h2>
                <span className="text-[12px] text-slate-500">
                  {s ? "进行中 + 今天到期 + 待整理" : ""}
                </span>
              </div>
              <Link to="/tasks" className="text-[12px] text-indigo-600 hover:text-indigo-700 inline-flex items-center gap-1">
                去整理 <ArrowRight size={12} />
              </Link>
            </div>

            <div className="flex items-center gap-2 px-1 pb-2.5 mb-1 border-b border-slate-200">
              <Plus size={14} className="text-slate-500 shrink-0" />
              <input
                value={quick}
                onChange={(e) => setQuick(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && quick.trim()) quickAdd.mutate(quick.trim());
                }}
                placeholder="想到什么就写一句，回车记下来"
                className="flex-1 min-w-0 h-7 bg-transparent outline-none text-[13px] placeholder:text-slate-500"
              />
              {quickAdd.isPending && <Loader2 size={13} className="animate-spin text-slate-500" />}
            </div>

            {summary.isLoading ? (
              <div className="space-y-2 py-2">
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-2/3" />
              </div>
            ) : !s || !s.tasks.length ? (
              <div className="py-6 text-center">
                <div className="text-[13px] text-slate-500">今天还没有要处理的任务</div>
                <p className="text-[12px] text-slate-500 mt-1">在上面写一句就会存进「待整理」，之后可以补时间和领域。</p>
              </div>
            ) : (
              <div className="divide-y divide-slate-200 -mx-1">
                {s.tasks.map((t) => (
                  <div key={t.id} className="group flex items-start gap-2.5 px-1 py-2">
                    <button
                      onClick={() => done.mutate(t.id)}
                      title="标记完成"
                      className="mt-[2px] w-[16px] h-[16px] shrink-0 rounded-full border border-slate-300 text-transparent hover:border-emerald-500 hover:text-emerald-500 flex items-center justify-center transition"
                    >
                      <Check size={10} strokeWidth={3} />
                    </button>
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] text-slate-800 truncate">{t.title}</div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] text-slate-500">
                        {t.domain_name && (
                          <span className="inline-flex items-center gap-1">
                            <span
                              className="w-[6px] h-[6px] rounded-full"
                              style={{ background: t.domain_color || "#8d8d8d" }}
                            />
                            {t.domain_name}
                          </span>
                        )}
                        <DueText task={t} />
                        {t.status === "in_progress" && (
                          <span className="text-indigo-600">{STATUS_META.in_progress.label}</span>
                        )}
                        {t.status === "inbox" && <span className="text-amber-600">待整理</span>}
                        {t.subtask_total > 0 && (
                          <span className="tabular-nums">
                            子任务 {t.subtask_done}/{t.subtask_total}
                          </span>
                        )}
                      </div>
                    </div>
                    <PriorityChip priority={t.priority} />
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <SectionTitle hint="来自日历">今日安排</SectionTitle>
            {s && s.calendar ? (
              <>
                <div className="flex items-center gap-2 mb-2.5">
                  <div className="flex-1 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={
                        "h-full rounded-full " +
                        (s.calendar.is_overloaded
                          ? "bg-rose-500"
                          : s.calendar.load.ratio > 0
                          ? "bg-indigo-500"
                          : "bg-emerald-400")
                      }
                      style={{ width: Math.min(s.calendar.load.ratio, 100) + "%" }}
                    />
                  </div>
                  <span
                    className={
                      "text-[12px] tabular-nums " +
                      (s.calendar.is_overloaded ? "text-rose-600 font-medium" : "text-slate-500")
                    }
                  >
                    已排 {s.calendar.load.ratio}%
                  </span>
                </div>

                {s.calendar.events.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/60 px-4 py-5 text-center">
                    <div className="text-[13px] text-slate-600 font-medium">今天还没排具体时间</div>
                    <p className="text-[12px] text-slate-500 mt-1.5 leading-relaxed">
                      把任务拖进日历，才知道今天到底做不做得完。
                    </p>
                    <button
                      onClick={() => template.mutate()}
                      className="btn-ghost h-7 mt-2.5 text-[12px]"
                      disabled={template.isPending}
                    >
                      {template.isPending ? <Loader2 size={12} className="animate-spin" /> : <Clock size={12} />}
                      先铺今天的作息模板
                    </button>
                  </div>
                ) : (
                  <div className="space-y-[3px]">
                    {s.calendar.events.slice(0, 8).map((ev) => (
                      <div key={ev.id} className="flex items-center gap-2">
                        <span className="w-11 shrink-0 text-right text-[12px] text-slate-500 tabular-nums">
                          {(ev.start || "").slice(11, 16)}
                        </span>
                        <span className="w-[3px] h-4 rounded-full shrink-0" style={{ background: ev.color }} />
                        <span
                          className={
                            "text-[13px] truncate " + (ev.is_fixed ? "text-slate-500" : "text-slate-800")
                          }
                        >
                          {ev.has_conflict && <span className="text-rose-500 mr-0.5">⚠</span>}
                          {ev.title}
                        </span>
                        {ev.task_id && (
                          <span className="badge bg-slate-100 text-slate-500 ml-auto shrink-0">任务</span>
                        )}
                      </div>
                    ))}
                    {s.calendar.events.length > 8 && (
                      <div className="text-[11px] text-slate-500 pl-14">
                        还有 {s.calendar.events.length - 8} 项…
                      </div>
                    )}
                  </div>
                )}

                <div className="mt-2.5 flex items-center justify-between">
                  {s.calendar.conflicts.length > 0 ? (
                    <span className="text-[12px] text-rose-600">
                      ⚠ {s.calendar.conflicts.length} 处时间重叠
                    </span>
                  ) : (
                    <span className="text-[12px] text-slate-500">
                      剩余弹性 {Math.max(100 - s.calendar.load.ratio, 0)}%
                    </span>
                  )}
                  <Link
                    to="/calendar"
                    className="text-[12px] text-indigo-600 hover:text-indigo-700 inline-flex items-center gap-1"
                  >
                    去日历安排 <ArrowRight size={12} />
                  </Link>
                </div>
              </>
            ) : (
              <Skeleton className="h-24 w-full" />
            )}
          </Card>
        </div>

        {/* 侧栏 */}
        <div className="space-y-4">
          <Card>
            <SectionTitle>系统状态</SectionTitle>
            <div className="space-y-2.5 text-[13px]">
              <Row label="运行环境" value={info.data ? "Python " + info.data.python : "—"} mono />
              <Row label="本地地址" value={info.data ? info.data.host + ":" + info.data.port : "—"} mono />
              <Row label="数据库" value={info.data ? bytes(info.data.db_size_bytes) : "—"} />
              <div className="divider my-1" />
              <div className="flex items-start gap-2 text-slate-500 leading-relaxed">
                <HardDrive size={13} className="mt-0.5 shrink-0" />
                <span className="break-all text-[12px]">{info.data?.data_dir || "读取中…"}</span>
              </div>
            </div>
          </Card>

          <Card>
            <SectionTitle>AI 服务</SectionTitle>
            <div className="flex items-center justify-between">
              <div className="text-[13px] text-slate-600">
                {s?.ai.enabled ? "已启用" : "已关闭"}
                <span className="text-slate-500"> · {s?.ai.model || "未配置模型"}</span>
              </div>
              <Badge tone={s?.ai.configured ? "green" : "amber"}>
                {s?.ai.configured ? "已配置 Key" : "未配置 Key"}
              </Badge>
            </div>
            <p className="text-[12px] text-slate-600 mt-2 leading-relaxed">
              未配置 API Key 时，任务、日历、项目、复盘等基础功能全部照常可用；AI 只提供建议，任何改动都需要你确认。
            </p>
            <Link to="/settings" className="text-[13px] text-indigo-600 hover:text-indigo-700 inline-flex items-center gap-1 mt-3">
              前往配置 <ArrowRight size={13} />
            </Link>
          </Card>

          <Card>
            <SectionTitle>开发进度</SectionTitle>
            <div className="space-y-2">
              {ROADMAP.map((p, i) => (
                <div key={p.name} className="flex items-center gap-2 text-[13px]">
                  {p.done ? (
                    <CheckCircle2 size={14} className="text-emerald-500 shrink-0" />
                  ) : (
                    <Circle size={14} className="text-slate-500 shrink-0" />
                  )}
                  <span className={p.done ? "text-slate-800" : "text-slate-500"}>{p.name}</span>
                  {(p.version || i === NEXT) && (
                    <span className="ml-auto text-[11px] text-slate-500">{p.version || "下一步"}</span>
                  )}
                </div>
              ))}
            </div>
          </Card>

          <Card className="bg-ink-900 border-ink-900 text-slate-300">
            <div className="flex items-center gap-2 text-[13px] font-medium">
              <Database size={14} className="text-indigo-300" /> 数据只在本机
            </div>
            <p className="text-[12px] text-slate-300 mt-2 leading-relaxed">
              所有数据存放在 D:\WorkLifeOS\data，复制这个文件夹即可换电脑。API Key 只保存在后端，永不出现在浏览器。
            </p>
          </Card>
        </div>
      </div>
    </div>
  );
}

function MetricCard(props: {
  label: string;
  value?: number;
  unit: string;
  icon: React.ReactNode;
  tone?: string;
  href?: string;
}) {
  const body = (
    <Card className="p-4 hover:border-slate-300 transition">
      <div className="flex items-center justify-between text-slate-500">
        <span className="text-[12px] text-slate-500">{props.label}</span>
        {props.icon}
      </div>
      <div className="mt-1 flex items-baseline gap-1">
        {props.value === undefined ? (
          <Skeleton className="h-7 w-10" />
        ) : (
          <>
            <span
              className="text-[23px] font-semibold tabular-nums"
              style={{ color: props.tone || "#161616" }}
            >
              {props.value}
            </span>
            <span className="text-[12px] text-slate-500">{props.unit}</span>
          </>
        )}
      </div>
    </Card>
  );
  if (!props.href) return body;
  return (
    <Link to={props.href} className="block">
      {body}
    </Link>
  );
}

function Row(props: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-slate-500">{props.label}</span>
      <span className={"text-slate-700 " + (props.mono ? "font-mono text-[12px]" : "")}>{props.value}</span>
    </div>
  );
}
