import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeftRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock3,
  Loader2,
  RotateCcw,
  ShieldAlert,
  SkipForward,
  X,
} from "lucide-react";
import { api, MigrationBucketItem, MigrationPreview, MigrationResult, Space } from "../../lib/api";
import { useToast } from "../Toast";

function errText(e: unknown) {
  return (e as { message?: string })?.message || "操作失败，请重试";
}

const SPACE_LABEL: Record<string, string> = { life: "LifeOS", work: "WorkOS" };

export default function MigrateDialog(props: {
  ids: string[];
  targetSpace: Space;
  onClose: () => void;
  onDone: () => void;
}) {
  const toast = useToast();
  const [step, setStep] = useState<"plan" | "done">("plan");
  const [busy, setBusy] = useState<"" | "dry" | "run">("");
  const [dry, setDry] = useState<MigrationResult | null>(null);
  const [result, setResult] = useState<MigrationResult | null>(null);
  const [rolledBack, setRolledBack] = useState(false);

  const previewQuery = useQuery({
    queryKey: ["migrate-preview", props.ids.join(","), props.targetSpace],
    queryFn: () =>
      api.post<MigrationPreview>("/migrations/preview", {
        task_ids: props.ids,
        to_space: props.targetSpace,
      }),
    enabled: props.ids.length > 0,
  });

  const plan = previewQuery.data;
  const movable = plan?.summary.movable ?? 0;

  async function doDryRun() {
    setBusy("dry");
    try {
      const data = await api.post<MigrationResult>("/migrations/run", {
        task_ids: props.ids,
        to_space: props.targetSpace,
        dry_run: true,
      });
      setDry(data);
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy("");
    }
  }

  async function doRun() {
    setBusy("run");
    try {
      const data = await api.post<MigrationResult>("/migrations/run", {
        task_ids: props.ids,
        to_space: props.targetSpace,
      });
      setResult(data);
      setStep("done");
      props.onDone();
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy("");
    }
  }

  async function doRollback() {
    if (!result?.batch_id) return;
    setBusy("run");
    try {
      const data = await api.post<{ restored: number; message: string }>(
        "/migrations/" + result.batch_id + "/rollback",
        {}
      );
      setRolledBack(true);
      props.onDone();
      toast.success(data.message);
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px]" onClick={props.onClose} />
      <div className="relative w-full sm:w-[460px] h-full bg-white shadow-2xl flex flex-col animate-in">
        <div className="h-12 shrink-0 px-4 flex items-center gap-2 border-b border-[#e0e0e0]">
          <ArrowLeftRight size={15} className="text-slate-500" />
          <span className="text-[13px] font-medium text-slate-700">
            迁移到 {SPACE_LABEL[props.targetSpace]}
          </span>
          <div className="flex-1" />
          <button
            onClick={props.onClose}
            className="w-8 h-8 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 flex items-center justify-center"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
          {step === "done" && result ? (
            <DonePanel
              result={result}
              rolledBack={rolledBack}
              busy={busy === "run"}
              onRollback={doRollback}
              onClose={props.onClose}
            />
          ) : previewQuery.isLoading ? (
            <div className="py-16 text-center text-[13px] text-slate-500">正在预检…</div>
          ) : previewQuery.isError ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-3 text-[12px] text-rose-700">
              {(previewQuery.error as Error)?.message || "预检失败"}
            </div>
          ) : plan ? (
            <>
              <div className="grid grid-cols-4 gap-1.5">
                <StatCell label="可迁移" value={plan.summary.movable} tone="indigo" />
                <StatCell label="跳过" value={plan.summary.skipped} tone="slate" />
                <StatCell label="需处理" value={plan.summary.need_fix} tone="amber" />
                <StatCell label="阻断" value={plan.summary.blocked} tone="rose" />
              </div>

              {plan.summary.blocked > 0 && (
                <Notice tone="rose" icon={<ShieldAlert size={13} />} title="有任务存在数据问题，先修正才能迁移">
                  <ul className="mt-1 space-y-0.5">
                    {plan.buckets.blocked.map((x) => (
                      <li key={x.task_id}>· {x.title}：{x.reason}</li>
                    ))}
                  </ul>
                </Notice>
              )}

              {plan.summary.need_fix > 0 && (
                <Notice tone="amber" icon={<AlertTriangle size={13} />} title="这些任务会跳过，不会硬搬">
                  <ul className="mt-1 space-y-0.5">
                    {plan.buckets.need_fix.map((x) => (
                      <li key={x.task_id}>· {x.title}：{x.reason}</li>
                    ))}
                  </ul>
                </Notice>
              )}

              {(plan.missing.due_date.length > 0 || plan.missing.planned.length > 0) && (
                <Notice
                  tone="amber"
                  icon={<Clock3 size={13} />}
                  title="有任务缺时间，迁移后仍为空（不会替你填）"
                >
                  <div className="mt-1 space-y-0.5">
                    {plan.missing.due_date.length > 0 && (
                      <div>· 缺截止时间 {plan.missing.due_date.length} 条</div>
                    )}
                    {plan.missing.planned.length > 0 && (
                      <div>· 缺执行时间 {plan.missing.planned.length} 条（不会生成日历块）</div>
                    )}
                  </div>
                </Notice>
              )}

              {plan.conflicts.length > 0 && (
                <Notice tone="slate" icon={<AlertTriangle size={13} />} title="目标空间这个时段已有安排（仅提示，不阻断）">
                  <ul className="mt-1 space-y-0.5">
                    {plan.conflicts.slice(0, 5).map((c) => (
                      <li key={c.task_id}>
                        · {c.title} 与「{c.sample.title}」重叠 {c.count} 处
                      </li>
                    ))}
                  </ul>
                </Notice>
              )}

              {plan.summary.skipped > 0 && (
                <Collapse
                  icon={<SkipForward size={12} />}
                  title={"跳过的 " + plan.summary.skipped + " 条"}
                >
                  <ul className="space-y-0.5">
                    {plan.buckets.skipped.map((x) => (
                      <li key={x.task_id}>
                        · {x.title || "（已删除的任务）"}：{x.reason}
                      </li>
                    ))}
                  </ul>
                </Collapse>
              )}

              {movable > 0 && (
                <Collapse icon={<ChevronRight size={12} />} title={"将迁移的 " + movable + " 条"}>
                  <ul className="space-y-0.5">
                    {plan.buckets.movable.map((x: MigrationBucketItem) => (
                      <li key={x.task_id} className="truncate">
                        · {x.title}
                        {x.event_count ? (
                          <span className="text-slate-500">（{x.event_count} 个日历块随行）</span>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </Collapse>
              )}

              {dry && (
                <div className="rounded-xl border border-indigo-300 bg-indigo-50/60 px-3.5 py-3 text-[12px] text-indigo-800 leading-relaxed">
                  <div className="font-medium">试运行结果（没有写入任何数据）</div>
                  <div className="mt-1">
                    将改动 {dry.task_count ?? 0} 条任务、{dry.event_count} 个日历块；
                    跳过 {dry.skipped} 条。
                  </div>
                </div>
              )}

              <p className="text-[12px] text-slate-500 leading-relaxed pt-1">
                迁移只改归属，不改任务内容；整批一个事务，任一条出错全部回滚。迁移后可以一键撤销。
              </p>
            </>
          ) : null}
        </div>

        {step === "plan" && (
          <div className="shrink-0 px-4 py-3 border-t border-[#e0e0e0] flex items-center gap-2">
            <button
              className="btn-ghost h-9"
              disabled={!plan || busy !== ""}
              onClick={doDryRun}
            >
              {busy === "dry" ? <Loader2 size={14} className="animate-spin" /> : null}
              试运行
            </button>
            <div className="flex-1" />
            <button className="btn-quiet h-9" onClick={props.onClose}>
              取消
            </button>
            <button
              className="btn-primary h-9"
              disabled={!plan || !plan.can_run || movable === 0 || busy !== ""}
              onClick={doRun}
            >
              {busy === "run" ? <Loader2 size={14} className="animate-spin" /> : null}
              迁移 {movable} 条
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function StatCell(props: { label: string; value: number; tone: "indigo" | "slate" | "amber" | "rose" }) {
  const tones = {
    indigo: "text-indigo-600 bg-indigo-50/70 border-indigo-200",
    slate: "text-slate-600 bg-slate-50 border-slate-300",
    amber: "text-amber-600 bg-amber-50/70 border-amber-100",
    rose: "text-rose-600 bg-rose-50/70 border-rose-100",
  };
  return (
    <div className={"rounded-xl border px-2 py-2 text-center " + tones[props.tone]}>
      <div className="text-[17px] font-semibold tabular-nums leading-none">{props.value}</div>
      <div className="text-[11px] mt-1 opacity-80">{props.label}</div>
    </div>
  );
}

function Notice(props: {
  tone: "amber" | "rose" | "slate";
  icon: React.ReactNode;
  title: string;
  children?: React.ReactNode;
}) {
  const tones = {
    amber: "border-amber-200 bg-amber-50/70 text-amber-800",
    rose: "border-rose-200 bg-rose-50/70 text-rose-800",
    slate: "border-slate-300 bg-slate-50 text-slate-600",
  };
  return (
    <div className={"rounded-xl border px-3 py-2.5 text-[12px] leading-relaxed " + tones[props.tone]}>
      <div className="flex items-center gap-1.5 font-medium">
        {props.icon}
        {props.title}
      </div>
      {props.children}
    </div>
  );
}

function Collapse(props: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-xl border border-slate-300">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center gap-1.5 px-3 py-2 text-[12px] text-slate-600 hover:bg-slate-50 rounded-xl"
      >
        {open ? <ChevronDown size={12} /> : props.icon}
        {props.title}
      </button>
      {open && <div className="px-3 pb-2 text-[12px] text-slate-500 leading-relaxed">{props.children}</div>}
    </div>
  );
}

function DonePanel(props: {
  result: MigrationResult;
  rolledBack: boolean;
  busy: boolean;
  onRollback: () => void;
  onClose: () => void;
}) {
  if (props.rolledBack) {
    return (
      <div className="py-10 text-center">
        <RotateCcw size={26} className="mx-auto text-slate-500" />
        <div className="mt-3 text-[14px] font-medium text-slate-800">已撤销这次迁移</div>
        <div className="mt-1 text-[12px] text-slate-500">任务与日历块都回到原来的空间了。</div>
        <button className="btn-ghost mt-4" onClick={props.onClose}>
          关闭
        </button>
      </div>
    );
  }

  const item = props.result;
  return (
    <div className="py-6">
      <CheckCircle2 size={28} className="mx-auto text-emerald-500" />
      <div className="mt-3 text-center text-[14px] font-medium text-slate-800">
        已迁移 {item.moved} 条任务到 {SPACE_LABEL[item.to_space]}
      </div>
      <div className="mt-1 text-center text-[12px] text-slate-500">
        {item.event_count} 个日历块一起换了空间
        {item.skipped > 0 ? "，" + item.skipped + " 条被跳过" : ""}
      </div>

      {item.need_fix.length > 0 && (
        <div className="mt-4">
          <Notice tone="amber" icon={<AlertTriangle size={13} />} title="这些没迁，需要你先处理">
            <ul className="mt-1 space-y-0.5">
              {item.need_fix.map((x) => (
                <li key={x.task_id}>· {x.title}：{x.reason}</li>
              ))}
            </ul>
          </Notice>
        </div>
      )}

      <div className="mt-5 flex items-center justify-center gap-2">
        <button className="btn-quiet" disabled={props.busy} onClick={props.onRollback}>
          {props.busy ? <Loader2 size={14} className="animate-spin" /> : <RotateCcw size={14} />}
          撤销这次迁移
        </button>
        <button className="btn-primary" onClick={props.onClose}>
          完成
        </button>
      </div>
      <p className="mt-4 text-center text-[11px] text-slate-500">
        撤销会把这一批任务和日历块一起搬回去；期间你手工改过的不会被动到。
      </p>
    </div>
  );
}

export function useMigrateTarget(current: Space): Space {
  return useMemo(() => (current === "life" ? "work" : "life"), [current]);
}
