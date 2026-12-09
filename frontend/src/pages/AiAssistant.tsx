import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Coffee,
  History,
  Loader2,
  Send,
  Settings as SettingsIcon,
  ShieldCheck,
  Sparkles,
  Timer,
  Wand2,
  Zap,
} from "lucide-react";
import { ApiError, AiContextPreview, AiHistoryItem, AiStatus, AiSuggestion, api } from "../lib/api";
import { Card, PageHeader, Skeleton } from "../components/ui";
import SuggestionCard from "../components/ai/SuggestionCard";
import { useToast } from "../components/Toast";
import { formatStamp } from "../lib/tasks";

type Scene = "daily_plan" | "temp_task" | "replan" | "weekly_report" | "chat";

const SCENE_META: { key: Scene; label: string; icon: React.ReactNode; hint: string; action: string }[] = [
  {
    key: "daily_plan",
    label: "每日规划",
    icon: <Sparkles size={13} />,
    hint: "今天该先做什么、大概几点做、哪些排不下",
    action: "生成今日规划",
  },
  {
    key: "temp_task",
    label: "临时任务",
    icon: <Zap size={13} />,
    hint: "领导临时派活、临时要出门——先记录，再看影响",
    action: "记录并分析",
  },
  {
    key: "replan",
    label: "计划调整",
    icon: <Timer size={13} />,
    hint: "加班、疲惫、突发情况，重排剩下的时间",
    action: "重新规划",
  },
  {
    key: "weekly_report",
    label: "本周复盘",
    icon: <History size={13} />,
    hint: "基于系统统计的事实，分开给观察、推测和建议",
    action: "生成本周复盘",
  },
  {
    key: "chat",
    label: "自由提问",
    icon: <Wand2 size={13} />,
    hint: "问任何安排上的问题；涉及改动会变成待确认动作",
    action: "提问",
  },
];

const QUICK_SCENARIOS = ["今天加班到 20:30", "下午被临时会议占了 2 小时", "今天精力很差，只想做简单的事"];

export default function AiAssistant() {
  const toast = useToast();
  const qc = useQueryClient();
  const [scene, setScene] = useState<Scene>("daily_plan");
  const [input, setInput] = useState("");
  const [current, setCurrent] = useState<AiSuggestion | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingSuggestion, setLoadingSuggestion] = useState(false);

  const status = useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<AiStatus>("/ai/status") });
  const context = useQuery({
    queryKey: ["ai-context"],
    queryFn: () => api.get<AiContextPreview>("/ai/context-preview"),
  });
  const history = useQuery({
    queryKey: ["ai-history"],
    queryFn: () => api.get<AiHistoryItem[]>("/ai/suggestions?limit=12"),
  });

  const available = status.data?.available ?? false;

  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ["ai-history"] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["task-stats"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["calendar"] });
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["project"] });
  };

  const run = useMutation({
    mutationFn: async () => {
      setError(null);
      const text = input.trim();
      if (scene === "temp_task") {
        if (!text) throw new ApiError(40000, "先用一句话说清这个临时任务");
        return api.post<AiSuggestion>("/ai/temp-task", { text });
      }
      if (scene === "weekly_report") {
        return api.post<AiSuggestion>("/ai/weekly-report", {});
      }
      return api.post<AiSuggestion>("/ai/run", { scene, user_input: text || null });
    },
    onSuccess: (data) => {
      setCurrent(data);
      toast.success(scene === "temp_task" ? "已记录任务并给出分析" : "建议已生成，确认后才生效");
      refreshAll();
    },
    onError: (e: unknown) => {
      const err = e as ApiError;
      setError(err.message || "生成失败");
    },
  });

  const apply = useMutation({
    mutationFn: async (input: { ids: number[]; spaces: Record<string, string> }) => {
      if (!current?.id) return null;
      const res = await api.post<{ ok: number; total: number; by_space: { life: number; work: number } }>(
        "/ai/suggestions/" + current.id + "/apply",
        { action_ids: input.ids, spaces: input.spaces }
      );
      const fresh = await api.get<AiSuggestion>("/ai/suggestions/" + current.id);
      setCurrent(fresh);
      return res;
    },
    onSuccess: (res) => {
      if (res) {
        const parts: string[] = [];
        if (res.by_space?.work) parts.push(`WorkOS ${res.by_space.work} 条`);
        if (res.by_space?.life) parts.push(`LifeOS ${res.by_space.life} 条`);
        toast.success(
          `已执行 ${res.ok}/${res.total} 条` + (parts.length ? `（${parts.join(" · ")}）` : "")
        );
      }
      refreshAll();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const undo = useMutation({
    mutationFn: async () => {
      if (!current?.id) return null;
      const res = await api.post<{ undone: number }>("/ai/suggestions/" + current.id + "/undo", {});
      const fresh = await api.get<AiSuggestion>("/ai/suggestions/" + current.id);
      setCurrent(fresh);
      return res;
    },
    onSuccess: (res) => {
      toast.info(`已撤销 ${res?.undone ?? 0} 条新建数据`);
      refreshAll();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const reject = useMutation({
    mutationFn: async () => {
      if (!current?.id) return;
      const fresh = await api.post<AiSuggestion>("/ai/suggestions/" + current.id + "/reject", { note: null });
      setCurrent(fresh);
    },
    onSuccess: () => {
      toast.info("已拒绝，没有改动任何数据");
      refreshAll();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  async function openHistory(id: string) {
    setLoadingSuggestion(true);
    try {
      const data = await api.get<AiSuggestion>("/ai/suggestions/" + id);
      setCurrent(data);
      setError(null);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setLoadingSuggestion(false);
    }
  }

  const meta = SCENE_META.find((s) => s.key === scene) || SCENE_META[0];

  return (
    <div className="animate-in">
      <PageHeader
        title="AI 助手"
        description="只给建议，从不直接改数据。任何改动都要你逐条勾选确认后才会写进系统。"
        actions={
          <Link to="/settings" className="btn-ghost h-8">
            <SettingsIcon size={14} /> AI 配置
          </Link>
        }
      />

      {!available && (
        <div className="mb-3.5 rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-3 flex items-start gap-2">
          <AlertTriangle size={15} className="text-amber-500 mt-0.5 shrink-0" />
          <div className="min-w-0">
            <div className="text-[13px] font-medium text-amber-800">AI 还不可用</div>
            <p className="text-[12px] text-amber-700/90 mt-0.5 leading-relaxed">
              {status.data?.message || "检查配置中…"}
            </p>
            <Link
              to="/settings"
              className="inline-flex items-center gap-1 text-[12px] text-amber-800 font-medium mt-1 hover:underline"
            >
              去设置页填 API Key <ArrowRight size={12} />
            </Link>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-[1fr_296px] gap-3.5">
        <div className="space-y-3.5 min-w-0">
          <Card pad={false}>
            <div className="px-3 pt-2.5 pb-2 border-b border-[#e0e0e0] flex flex-wrap gap-1">
              {SCENE_META.map((s) => (
                <button
                  key={s.key}
                  onClick={() => {
                    setScene(s.key);
                    setInput("");
                    setError(null);
                  }}
                  className={
                    "h-7 px-2.5 rounded-md text-[12px] flex items-center gap-1.5 transition " +
                    (scene === s.key
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100")
                  }
                >
                  {s.icon}
                  {s.label}
                </button>
              ))}
            </div>

            <div className="p-3.5">
              <div className="text-[12px] text-slate-500 mb-2">{meta.hint}</div>

              {scene === "replan" && (
                <div className="flex flex-wrap gap-1.5 mb-2">
                  {QUICK_SCENARIOS.map((q) => (
                    <button
                      key={q}
                      onClick={() => setInput(q)}
                      className="h-6 px-2 rounded-md text-[12px] border border-slate-300 text-slate-600 hover:bg-slate-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}

              {scene !== "weekly_report" && (
                <textarea
                  className="input min-h-[76px] resize-y"
                  placeholder={
                    scene === "temp_task"
                      ? "例：领导临时安排我今天整理招聘报告，预计两个小时，要求今天完成"
                      : scene === "chat"
                      ? "例：这周四晚上有个饭局，帮我看怎么安排英语练习"
                      : scene === "replan"
                      ? "说明变化，例如「今天加班到 20:30」"
                      : "可选：补充今天的特殊情况（身体不舒服、家里有事等）"
                  }
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                />
              )}

              {scene === "weekly_report" && (
                <div className="rounded-lg bg-slate-50 px-3 py-2.5 text-[12px] text-slate-500 leading-relaxed">
                  会用系统统计的本周数据（完成数、延期数、各领域耗时）作为事实，再让 AI 写观察与建议。
                  两部分会分开显示，你可以自己判断哪些是猜的。
                </div>
              )}

              <div className="mt-2.5 flex items-center gap-2">
                <button
                  onClick={() => run.mutate()}
                  disabled={run.isPending || !available || (scene === "temp_task" && !input.trim())}
                  className="btn-primary h-8"
                >
                  {run.isPending ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
                  {meta.action}
                </button>
                {run.isPending && <span className="text-[12px] text-slate-500">模型正在思考，通常 5–20 秒</span>}
                {!available && <span className="text-[12px] text-slate-500">配置 API Key 后可用</span>}
                <div className="flex-1" />
                {current && (
                  <button
                    onClick={() => {
                      setCurrent(null);
                      setError(null);
                    }}
                    className="text-[12px] text-slate-500 hover:text-slate-600"
                  >
                    清空结果
                  </button>
                )}
              </div>
            </div>
          </Card>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-3">
              <div className="flex items-center gap-1.5 text-[13px] font-medium text-rose-700">
                <AlertTriangle size={14} /> 生成失败
              </div>
              <p className="text-[12px] text-rose-700/90 mt-1 leading-relaxed">{error}</p>
              <p className="text-[12px] text-rose-500 mt-1">没有写入任何数据，任务和日历照常可用。</p>
            </div>
          )}

          {run.isPending && (
            <div className="rounded-2xl border border-[#c6c6c6] bg-white p-4 space-y-2.5">
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-3 w-full" />
              <Skeleton className="h-3 w-5/6" />
              <Skeleton className="h-16 w-full" />
            </div>
          )}

          {!run.isPending && current && (
            <SuggestionCard
              data={current}
              onApply={async (ids, spaces) => {
                await apply.mutateAsync({ ids, spaces });
              }}
              onReject={async () => {
                await reject.mutateAsync();
              }}
              onUndo={async () => {
                await undo.mutateAsync();
              }}
            />
          )}

          {!run.isPending && !current && !error && (
            <Card>
              <div className="flex items-start gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-500 flex items-center justify-center shrink-0">
                  <Coffee size={15} />
                </div>
                <div>
                  <div className="text-[13px] font-medium text-slate-800">从这里开始</div>
                  <p className="text-[13px] text-slate-500 mt-1 leading-relaxed">
                    最常用的是「每日规划」：点一下，它会看着你今天的日程负荷和待办，说出今天真正该做哪三件、
                    哪件其实今天做不完。觉得建议不合理，就整条拒绝，不会有任何改动。
                  </p>
                </div>
              </div>
            </Card>
          )}
        </div>

        {/* 侧栏 */}
        <div className="space-y-3.5">
          <Card>
            <div className="flex items-center gap-1.5 mb-2">
              <ShieldCheck size={13} className="text-emerald-500" />
              <span className="text-[13px] font-medium text-slate-700">本次会发送的数据</span>
            </div>
            {context.data ? (
              <>
                <div className="grid grid-cols-2 gap-y-1.5 text-[12px]">
                  <span className="text-slate-500">任务</span>
                  <span className="text-right text-slate-700 tabular-nums">{context.data.summary.tasks} 条</span>
                  <span className="text-slate-500">今日日程</span>
                  <span className="text-right text-slate-700 tabular-nums">
                    {context.data.summary.today_events} 项
                  </span>
                  <span className="text-slate-500">进行中项目</span>
                  <span className="text-right text-slate-700 tabular-nums">{context.data.summary.projects} 个</span>
                  <span className="text-slate-500">个人规则</span>
                  <span className="text-right text-slate-700 tabular-nums">{context.data.summary.rules} 条</span>
                </div>
                <div className="mt-2 space-y-1">
                  {context.data.scope.map((s) => (
                    <div key={s.key} className="flex items-center gap-1.5 text-[11px]">
                      <span
                        className={
                          "w-1.5 h-1.5 rounded-full " + (s.enabled ? "bg-emerald-500" : "bg-slate-300")
                        }
                      />
                      <span className={s.enabled ? "text-slate-600" : "text-slate-500 line-through"}>{s.label}</span>
                    </div>
                  ))}
                </div>
                <div className="mt-2 text-[11px] text-slate-500 leading-relaxed">
                  不会上传完整数据库，也不含 API Key。发送范围可在设置页调整。
                </div>
              </>
            ) : (
              <Skeleton className="h-20 w-full" />
            )}
          </Card>

          <Card pad={false}>
            <div className="px-3.5 py-2.5 border-b border-[#e0e0e0] flex items-center gap-1.5">
              <History size={13} className="text-slate-500" />
              <span className="text-[13px] font-medium text-slate-700">历史建议</span>
              <span className="text-[11px] text-slate-500">{history.data?.length || 0}</span>
            </div>
            <div className="max-h-[300px] overflow-y-auto">
              {loadingSuggestion && <div className="px-3.5 py-3 text-[12px] text-slate-500">读取中…</div>}
              {(history.data || []).length === 0 ? (
                <div className="px-3.5 py-5 text-center text-[12px] text-slate-500">还没有生成过建议</div>
              ) : (
                (history.data || []).map((h) => (
                  <button
                    key={h.id}
                    onClick={() => openHistory(h.id)}
                    className={
                      "block w-full text-left px-3.5 py-2 border-b border-[#e0e0e0] last:border-0 hover:bg-slate-50 " +
                      (current?.id === h.id ? "bg-indigo-50/50" : "")
                    }
                  >
                    <div className="flex items-center gap-1.5">
                      <span className="text-[11px] px-1 rounded bg-slate-100 text-slate-500">{h.scene_label}</span>
                      <span className="text-[11px] text-slate-500">{h.action_count} 条动作</span>
                      <div className="flex-1" />
                      <span
                        className={
                          "text-[11px] " +
                          (h.status === "applied"
                            ? "text-emerald-600"
                            : h.status === "rejected"
                            ? "text-slate-500"
                            : "text-amber-600")
                        }
                      >
                        {h.status === "applied"
                          ? "已执行"
                          : h.status === "rejected"
                          ? "已拒绝"
                          : h.status === "partially_applied"
                          ? "部分执行"
                          : h.status === "failed"
                          ? "失败"
                          : "待确认"}
                      </span>
                    </div>
                    <div className="text-[12px] text-slate-600 truncate mt-0.5">{h.summary}</div>
                    <div className="text-[11px] text-slate-500">{formatStamp(h.created_at)}</div>
                  </button>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
