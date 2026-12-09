import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  Info,
  Loader2,
  Sparkles,
  Undo2,
  X,
  XCircle,
} from "lucide-react";
import { AiAction, AiSuggestion } from "../../lib/api";
import { QUADRANT_META, formatMinutes, formatStamp } from "../../lib/tasks";

const SPACE_CHIP: Record<string, { label: string; cls: string }> = {
  work: { label: "WorkOS", cls: "bg-indigo-50 text-indigo-700 border-indigo-200" },
  life: { label: "LifeOS", cls: "bg-slate-100 text-slate-800 border-slate-300" },
  none: { label: "选空间", cls: "bg-amber-50 text-amber-800 border-amber-300" },
};

const SPACE_LABEL: Record<string, string> = { work: "WorkOS", life: "LifeOS" };

const FIELD_LABEL: Record<string, string> = {
  priority: "优先级",
  quadrant: "四象限",
  due_date: "截止时间",
  estimated_duration: "预计耗时",
  planned_start: "计划开始",
  planned_end: "计划结束",
  start: "开始",
  end: "结束",
  duration: "时长",
  new_due: "新截止",
  reason: "原因",
  title: "标题",
  status: "状态",
  subtasks: "子任务",
};

const STATUS_META: Record<string, { label: string; cls: string }> = {
  pending: { label: "待确认", cls: "bg-amber-50 text-amber-700" },
  applied: { label: "已执行", cls: "bg-emerald-50 text-emerald-700" },
  partially_applied: { label: "部分执行", cls: "bg-slate-100 text-slate-700" },
  rejected: { label: "已拒绝", cls: "bg-slate-100 text-slate-600" },
  failed: { label: "执行失败", cls: "bg-rose-50 text-rose-600" },
};

function fmt(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "（空）";
  if (key === "quadrant") {
    const meta = QUADRANT_META[value as keyof typeof QUADRANT_META];
    return meta ? meta.label : String(value);
  }
  if (key === "estimated_duration" || key === "duration") return formatMinutes(Number(value));
  if (key === "start" || key === "end" || key === "due_date" || key === "new_due" || key.indexOf("planned") === 0)
    return formatStamp(String(value));
  if (typeof value === "boolean") return value ? "是" : "否";
  if (Array.isArray(value)) {
    if (!value.length) return "（空）";
    const names = value.map((item) => {
      if (item && typeof item === "object" && "title" in (item as Record<string, unknown>)) {
        const row = item as Record<string, unknown>;
        const min = row.estimated_duration ? ` ${formatMinutes(Number(row.estimated_duration))}` : "";
        return `${String(row.title)}${min}`;
      }
      return String(item);
    });
    return names.join(" / ");
  }
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function SuggestionCard(props: {
  data: AiSuggestion;
  onApply: (ids: number[], spaces: Record<string, string>) => Promise<void>;
  onReject: () => Promise<void>;
  onUndo?: () => Promise<void>;
}) {
  const { data } = props;
  const [selected, setSelected] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  // 用户在卡上改过的空间：序号 → life/work
  const [spaces, setSpaces] = useState<Record<number, "life" | "work">>({});

  const applicable = useMemo(
    () =>
      (data.proposed_actions || [])
        .map((a, i) => ({ a, i }))
        .filter((x) => !x.a.invalid && !x.a.stale && !x.a.applied),
    [data]
  );

  useEffect(() => {
    setSelected(applicable.map((x) => x.i));
    const seed: Record<number, "life" | "work"> = {};
    (data.proposed_actions || []).forEach((a, i) => {
      if (a.space === "life" || a.space === "work") seed[i] = a.space;
    });
    setSpaces(seed);
  }, [data.id]);

  const spaceOf = (i: number): "life" | "work" | null => {
    if (spaces[i]) return spaces[i];
    const a = data.proposed_actions[i];
    return a?.space === "life" || a?.space === "work" ? a.space : null;
  };

  const tally = useMemo(() => {
    const out = { life: 0, work: 0, unclear: 0 };
    selected.forEach((i) => {
      const s = spaceOf(i);
      if (s === "life") out.life += 1;
      else if (s === "work") out.work += 1;
      else out.unclear += 1;
    });
    return out;
  }, [selected, spaces, data]);

  const blocked = tally.unclear > 0;
  const undoCandidate = (data.applied_objects || []).some((o) => !o.undone);

  const pending = data.status === "pending" || data.status === "partially_applied";
  const statusMeta = STATUS_META[data.status] || STATUS_META.pending;

  const toggle = (i: number) =>
    setSelected((prev) => (prev.indexOf(i) >= 0 ? prev.filter((x) => x !== i) : prev.concat(i)));

  return (
    <div className="rounded-2xl border border-[#c6c6c6] bg-white shadow-card overflow-hidden">
      <div className="px-4 py-3 border-b border-[#e0e0e0] flex items-center gap-2">
        <Sparkles size={14} className="text-indigo-500" />
        <span className="text-[12px] font-medium text-slate-700">{data.scene_label}</span>
        <span className={"badge " + statusMeta.cls}>{statusMeta.label}</span>
        <div className="flex-1" />
        {data.meta?.latency_ms !== undefined && (
          <span className="text-[11px] text-slate-500 tabular-nums">
            {data.meta.model} · {(data.meta.latency_ms / 1000).toFixed(1)}s
          </span>
        )}
      </div>

      <div className="px-4 py-3.5 space-y-3.5">
        <div className="text-[14px] font-semibold text-slate-900 leading-relaxed">{data.summary}</div>

        {data.facts && (
          <div className="rounded-xl bg-slate-50 px-3 py-2.5">
            <div className="text-[11px] font-medium text-slate-500 mb-1.5">本周事实（系统统计，非模型推测）</div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <Fact label="完成任务" value={String(data.facts.completed_count ?? 0)} />
              <Fact label="新建任务" value={String(data.facts.created_count ?? 0)} />
              <Fact label="延期任务" value={String(data.facts.deferred_count ?? 0)} />
              <Fact label="预计 / 实际" value={formatMinutes(Number(data.facts.planned_minutes || 0)) + " / " + formatMinutes(Number(data.facts.actual_minutes || 0))} />
            </div>
          </div>
        )}

        {data.observations.length > 0 && (
          <div>
            <div className="text-[11px] font-medium text-slate-500 mb-1">看到的情况</div>
            <ul className="space-y-1">
              {data.observations.map((o, i) => (
                <li key={i} className="flex items-start gap-1.5 text-[13px] text-slate-700 leading-relaxed">
                  <span className="w-1 h-1 rounded-full bg-slate-300 mt-[7px] shrink-0" />
                  {o}
                </li>
              ))}
            </ul>
          </div>
        )}

        {data.recommendations.length > 0 && (
          <div>
            <div className="text-[11px] font-medium text-slate-500 mb-1.5">建议</div>
            <div className="space-y-1.5">
              {data.recommendations.map((r, i) => (
                <div key={i} className="rounded-lg border border-[#e0e0e0] px-2.5 py-2">
                  <div className="text-[13px] font-medium text-slate-800">
                    {i + 1}. {r.title}
                  </div>
                  {r.detail && <div className="text-[12px] text-slate-600 mt-0.5 leading-relaxed">{r.detail}</div>}
                  {r.why && <div className="text-[11px] text-slate-500 mt-0.5">理由：{r.why}</div>}
                </div>
              ))}
            </div>
          </div>
        )}

        {data.proposed_actions.length > 0 && (
          <div>
            <div className="flex items-baseline justify-between mb-1.5">
              <span className="text-[11px] font-medium text-slate-500">
                要改的 {data.proposed_actions.length} 处（勾选后才执行）
              </span>
              {pending && applicable.length > 0 && (
                <button
                  onClick={() =>
                    setSelected(
                      selected.length === applicable.length ? [] : applicable.map((x) => x.i)
                    )
                  }
                  className="text-[11px] text-indigo-600 hover:text-indigo-700"
                >
                  {selected.length === applicable.length ? "全不选" : "全选"}
                </button>
              )}
            </div>

            {/* 落点汇总：执行前先让人看一眼「这些要进哪个空间」 */}
            {pending && selected.length > 0 && (
              <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] tabular-nums">
                <span className="text-slate-600">将写入</span>
                {tally.work > 0 && <span className="font-medium text-indigo-700">WorkOS {tally.work} 条</span>}
                {tally.life > 0 && <span className="font-medium text-slate-800">LifeOS {tally.life} 条</span>}
                {tally.unclear > 0 && (
                  <span className="font-medium text-amber-800">{tally.unclear} 条还没选空间</span>
                )}
              </div>
            )}

            <div className="space-y-1.5">
              {data.proposed_actions.map((a, i) => (
                <ActionRow
                  key={i}
                  index={i}
                  action={a}
                  checked={selected.indexOf(i) >= 0}
                  disabled={!pending || a.invalid || a.stale || !!a.applied}
                  space={spaceOf(i)}
                  onToggle={() => toggle(i)}
                  onSpace={(next) => setSpaces((prev) => ({ ...prev, [i]: next }))}
                />
              ))}
            </div>
          </div>
        )}

        {data.affected_items.length > 0 && (
          <div className="flex items-start gap-1.5 text-[12px] text-slate-500">
            <Info size={12} className="mt-0.5 shrink-0" />
            <span>会影响到：{data.affected_items.join("、")}</span>
          </div>
        )}

        {data.warnings.length > 0 && (
          <div className="rounded-lg bg-amber-50/80 border border-amber-100 px-2.5 py-2">
            <div className="flex items-center gap-1 text-[11px] font-medium text-amber-700">
              <AlertTriangle size={11} /> 需要注意
            </div>
            <ul className="mt-1 space-y-0.5">
              {data.warnings.map((w, i) => (
                <li key={i} className="text-[12px] text-amber-800/90 leading-relaxed">
                  · {w}
                </li>
              ))}
            </ul>
          </div>
        )}

        {pending && (
          <div className="flex items-center gap-2 pt-1">
            <button
              disabled={selected.length === 0 || busy || blocked}
              onClick={async () => {
                setBusy(true);
                try {
                  const payload: Record<string, string> = {};
                  selected.forEach((i) => {
                    const s = spaceOf(i);
                    if (s) payload[String(i)] = s;
                  });
                  await props.onApply(selected.slice().sort((a, b) => a - b), payload);
                } finally {
                  setBusy(false);
                }
              }}
              className="btn-primary h-8"
            >
              {busy ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
              执行选中的 {selected.length} 条
            </button>
            <button
              disabled={busy}
              onClick={async () => {
                if (!rejecting) {
                  setRejecting(true);
                  return;
                }
                setBusy(true);
                try {
                  await props.onReject();
                } finally {
                  setBusy(false);
                }
              }}
              className={
                "h-8 px-3 rounded-md text-[13px] font-medium " +
                (rejecting ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-100")
              }
            >
              {rejecting ? "确认全部拒绝？" : "都不要"}
            </button>
            <div className="flex-1" />
            <span className="text-[11px] text-slate-500">
              {blocked ? "有动作还没选空间，选完才能执行" : "未执行前不会改动任何数据"}
            </span>
          </div>
        )}

        {!pending && undoCandidate && props.onUndo && (
          <div className="flex items-center gap-2 pt-1">
            <button
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await props.onUndo!();
                } finally {
                  setBusy(false);
                }
              }}
              className="btn-ghost h-8"
            >
              {busy ? <Loader2 size={13} className="animate-spin" /> : <Undo2 size={13} />}
              撤销这次执行
            </button>
            <span className="text-[11px] text-slate-500">
              只撤销这次新建的任务/项目，改过的旧数据请手工调整
            </span>
          </div>
        )}

        {!pending && data.decided_at && (
          <div className="text-[11px] text-slate-500">处理时间：{formatStamp(data.decided_at)}</div>
        )}
      </div>
    </div>
  );
}

function Fact(props: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[11px] text-slate-500">{props.label}</div>
      <div className="text-[13px] font-medium text-slate-700 tabular-nums">{props.value}</div>
    </div>
  );
}

function ActionRow(props: {
  index: number;
  action: AiAction;
  checked: boolean;
  disabled: boolean;
  space: "life" | "work" | null;
  onToggle: () => void;
  onSpace: (next: "life" | "work") => void;
}) {
  const a = props.action;
  const blockReason = a.invalid ? a.message : a.stale ? a.message : "";
  // 新建类动作：标题已经在标题行展示了，diff 里就不再重复一遍「标题」字段
  const createTitle = String((a.after || {}).title || (a.after || {}).name || "");
  const diffKeys = Object.keys(a.after || {}).filter(
    (k) => !(a.kind === "create_task" && k === "title") && !(a.kind === "create_project" && k === "name")
  );
  const isCreate = a.kind === "create_task";
  const chip = SPACE_CHIP[props.space || "none"];

  return (
    <div
      className={
        "rounded-lg border px-2.5 py-2 transition " +
        (a.applied
          ? "border-emerald-100 bg-emerald-50/40"
          : a.invalid || a.stale
          ? "border-rose-100 bg-rose-50/40"
          : props.checked
          ? "border-indigo-300 bg-indigo-50/40"
          : "border-[#e0e0e0]")
      }
    >
      <div className="flex items-start gap-2">
        <button
          onClick={props.onToggle}
          disabled={props.disabled}
          className={
            "mt-[2px] w-[16px] h-[16px] rounded border flex items-center justify-center shrink-0 " +
            (a.applied
              ? "bg-emerald-500 border-emerald-500 text-white"
              : props.checked
              ? "bg-indigo-600 border-indigo-600 text-white"
              : "border-slate-300 text-transparent") +
            (props.disabled && !a.applied ? " opacity-50" : "")
          }
        >
          {a.applied ? <Check size={10} /> : <Check size={10} />}
        </button>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-[11px] px-1 rounded bg-slate-100 text-slate-600">{a.kind_label}</span>
            <span className="text-[13px] text-slate-900 font-medium truncate">
              {a.kind === "create_task" || a.kind === "create_project"
                ? createTitle || a.kind_label
                : a.target_title || "（未找到对象）"}
            </span>
            {a.applied && <span className="badge bg-emerald-50 text-emerald-700">已执行</span>}
            {(a.invalid || a.stale) && (
              <span className="badge bg-rose-50 text-rose-600">{a.stale ? "数据已变" : "无效"}</span>
            )}
            {/* 空间徽章：点一下在 LifeOS / WorkOS 之间切换，执行前改都算数 */}
            {!a.applied && !a.invalid && !a.stale && (
              <button
                type="button"
                disabled={props.disabled}
                onClick={() => props.onSpace(props.space === "work" ? "life" : "work")}
                title={
                  a.space_reason
                    ? a.space_reason + "（点击切换空间）"
                    : "点击切换空间"
                }
                className={
                  "inline-flex items-center gap-1 h-5 px-1.5 rounded border text-[11px] font-medium transition " +
                  chip.cls +
                  (props.disabled ? " opacity-60 cursor-default" : " hover:brightness-95")
                }
              >
                {chip.label}
                {a.space_source === "ai" && <span className="text-[10px] opacity-70">AI</span>}
                {a.space_conflict && <span className="text-[10px] opacity-70">·改</span>}
              </button>
            )}
          </div>

          {diffKeys.length > 0 && (
            <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
              {diffKeys.map((key) => (
                <span key={key} className="inline-flex items-center gap-1 text-[12px]">
                  <span className="text-slate-500">{FIELD_LABEL[key] || key}</span>
                  {!isCreate && key in (a.before || {}) && (
                    <>
                      <span className="text-slate-500 line-through decoration-slate-300">
                        {fmt(key, a.before[key])}
                      </span>
                      <ArrowRight size={10} className="text-slate-500" />
                    </>
                  )}
                  <span className="text-indigo-700 font-medium">{fmt(key, a.after[key])}</span>
                </span>
              ))}
            </div>
          )}

          {a.reason && <div className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">{a.reason}</div>}
          {!a.applied && a.space_reason && (
            <div className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">
              落点：{SPACE_LABEL[props.space || ""] || "待选"} · {a.space_reason}
            </div>
          )}
          {blockReason && <div className="text-[11px] text-rose-600 mt-0.5">{blockReason}</div>}
          {a.apply_message && a.applied === false && (
            <div className="text-[11px] text-rose-600 mt-0.5">{a.apply_message}</div>
          )}
        </div>
        {a.applied ? (
          <CheckCircle2 size={14} className="text-emerald-500 shrink-0 mt-[2px]" />
        ) : a.invalid || a.stale ? (
          <XCircle size={14} className="text-rose-400 shrink-0 mt-[2px]" />
        ) : null}
      </div>
    </div>
  );
}
