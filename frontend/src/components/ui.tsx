import React from "react";

export function PageHeader(props: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight text-slate-900">{props.title}</h1>
        {props.description && (
          <p className="text-[13px] text-slate-500 mt-1.5 max-w-2xl leading-relaxed">
            {props.description}
          </p>
        )}
      </div>
      {props.actions && <div className="flex items-center gap-2">{props.actions}</div>}
    </div>
  );
}

export function Card(props: {
  children: React.ReactNode;
  className?: string;
  pad?: boolean;
}) {
  return (
    <div className={"card " + (props.pad === false ? "" : "card-pad") + " " + (props.className || "")}>
      {props.children}
    </div>
  );
}

export function SectionTitle(props: { children: React.ReactNode; hint?: string }) {
  return (
    <div className="flex items-baseline justify-between mb-3">
      <h2 className="text-[14px] font-semibold text-slate-800">{props.children}</h2>
      {props.hint && <span className="text-[12px] text-slate-500">{props.hint}</span>}
    </div>
  );
}

export function Badge(props: {
  children: React.ReactNode;
  tone?: "slate" | "indigo" | "green" | "amber" | "rose" | "blue";
}) {
  const tones: Record<string, string> = {
    slate: "bg-slate-100 text-slate-600",
    indigo: "bg-indigo-50 text-indigo-600",
    green: "bg-emerald-50 text-emerald-700",
    amber: "bg-amber-50 text-amber-700",
    rose: "bg-rose-50 text-rose-600",
    blue: "bg-slate-100 text-slate-700",
  };
  return <span className={"badge " + tones[props.tone || "slate"]}>{props.children}</span>;
}

export function Field(props: {
  label: string;
  hint?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <label className={"block " + (props.className || "")}>
      <span className="label">{props.label}</span>
      {props.children}
      {props.hint && <span className="block text-[11px] text-slate-500 mt-1">{props.hint}</span>}
    </label>
  );
}

export function Toggle(props: { checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <button
      type="button"
      disabled={props.disabled}
      onClick={() => props.onChange(!props.checked)}
      className={
        "relative inline-flex h-[22px] w-[38px] shrink-0 items-center rounded-full transition " +
        (props.checked ? "bg-indigo-600" : "bg-slate-300") +
        (props.disabled ? " opacity-50 cursor-not-allowed" : "")
      }
      aria-pressed={props.checked}
    >
      <span
        className={
          "inline-block h-[18px] w-[18px] transform rounded-full bg-white shadow transition " +
          (props.checked ? "translate-x-[18px]" : "translate-x-[2px]")
        }
      />
    </button>
  );
}

export function EmptyState(props: {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-6">
      {props.icon && (
        <div className="w-11 h-11 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-center text-slate-500 mb-3">
          {props.icon}
        </div>
      )}
      <div className="text-[14px] font-medium text-slate-700">{props.title}</div>
      {props.description && (
        <p className="text-[13px] text-slate-500 mt-1.5 max-w-md leading-relaxed">
          {props.description}
        </p>
      )}
      {props.action && <div className="mt-4">{props.action}</div>}
    </div>
  );
}

export function Stat(props: {
  label: string;
  value: React.ReactNode;
  sub?: string;
  accent?: string;
}) {
  return (
    <div className="card p-4">
      <div className="text-[12px] text-slate-500">{props.label}</div>
      <div className="mt-1.5 flex items-baseline gap-1.5">
        <span className="text-[24px] font-semibold tracking-tight" style={{ color: props.accent || "#161616" }}>
          {props.value}
        </span>
        {props.sub && <span className="text-[12px] text-slate-500">{props.sub}</span>}
      </div>
    </div>
  );
}

export function Skeleton(props: { className?: string }) {
  return <div className={"animate-pulse bg-slate-100 rounded-lg " + (props.className || "h-4 w-24")} />;
}

export function LoadingBlock() {
  return (
    <div className="space-y-3">
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}
