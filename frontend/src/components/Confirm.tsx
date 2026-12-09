import React from "react";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";

/** 统一的二次确认弹窗：用于日程冲突、覆盖模板、删除等"绝不做静默处理"的操作。 */
export default function Confirm(props: {
  open: boolean;
  title: string;
  description?: string;
  items?: string[];
  confirmText?: string;
  cancelText?: string;
  tone?: "danger" | "normal";
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!props.open) return null;
  const danger = props.tone === "danger";
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4">
      <div className="absolute inset-0 bg-slate-900/30 backdrop-blur-[1px]" onClick={props.onCancel} />
      <div className="relative w-full max-w-[420px] bg-white rounded-2xl shadow-2xl p-5 animate-in">
        <div className="flex items-start gap-2.5">
          <div
            className={
              "w-8 h-8 shrink-0 rounded-lg flex items-center justify-center " +
              (danger ? "bg-rose-50 text-rose-500" : "bg-indigo-50 text-indigo-500")
            }
          >
            {danger ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
          </div>
          <div className="min-w-0">
            <div className="text-[14px] font-semibold text-slate-800">{props.title}</div>
            {props.description && (
              <p className="text-[13px] text-slate-500 mt-1 leading-relaxed whitespace-pre-line">
                {props.description}
              </p>
            )}
          </div>
        </div>

        {props.items && props.items.length > 0 && (
          <ul className="mt-3 max-h-40 overflow-y-auto rounded-lg bg-slate-50 px-3 py-2 space-y-1">
            {props.items.map((item, i) => (
              <li key={i} className="text-[12px] text-slate-600">
                · {item}
              </li>
            ))}
          </ul>
        )}

        <div className="mt-4 flex justify-end gap-2">
          <button onClick={props.onCancel} className="btn-ghost h-8">
            {props.cancelText || "取消"}
          </button>
          <button
            onClick={props.onConfirm}
            disabled={props.loading}
            className={
              "h-8 px-3 rounded-lg text-[13px] font-medium text-white flex items-center gap-1.5 " +
              (danger ? "bg-rose-600 hover:bg-rose-700" : "bg-indigo-600 hover:bg-indigo-700")
            }
          >
            {props.loading && <Loader2 size={13} className="animate-spin" />}
            {props.confirmText || "确认"}
          </button>
        </div>
      </div>
    </div>
  );
}
