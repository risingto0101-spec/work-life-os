import { Check, Construction, Info } from "lucide-react";
import { Card } from "./ui";

export default function PhaseNotice(props: {
  phase: string;
  title: string;
  intro: string;
  features: string[];
  acceptance: string[];
  note?: string;
}) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <Card className="lg:col-span-2">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-xl bg-amber-50 border border-amber-100 flex items-center justify-center shrink-0">
            <Construction size={17} className="text-amber-600" />
          </div>
          <div>
            <div className="text-[14px] font-semibold text-slate-800">{props.title}</div>
            <p className="text-[13px] text-slate-500 mt-1 leading-relaxed">{props.intro}</p>
          </div>
        </div>

        <div className="mt-5 grid sm:grid-cols-2 gap-5">
          <div>
            <div className="text-[12px] font-medium text-slate-500 mb-2">本阶段将实现</div>
            <ul className="space-y-1.5">
              {props.features.map((f) => (
                <li key={f} className="flex items-start gap-2 text-[13px] text-slate-700 leading-relaxed">
                  <span className="w-1 h-1 rounded-full bg-slate-300 mt-[7px] shrink-0" />
                  {f}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <div className="text-[12px] font-medium text-slate-500 mb-2">验收标准</div>
            <ul className="space-y-1.5">
              {props.acceptance.map((f) => (
                <li key={f} className="flex items-start gap-2 text-[13px] text-slate-700 leading-relaxed">
                  <Check size={12} className="text-emerald-500 mt-[3px] shrink-0" />
                  {f}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="mt-5 rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-3 text-[12px] text-slate-600 leading-relaxed flex gap-2">
          <Info size={13} className="text-slate-500 mt-0.5 shrink-0" />
          <span>
            本页面当前没有可操作的功能，因此不放置按钮——避免出现“能点但没用”的假按钮。该模块交付后，
            这里会直接变成可用界面。
          </span>
        </div>
      </Card>

      <Card>
        <div className="text-[12px] font-medium text-slate-500">当前阶段</div>
        <div className="mt-2 text-[20px] font-semibold text-slate-900">Phase 1</div>
        <div className="text-[13px] text-slate-500 mt-1">基础框架已交付 v0.1</div>

        <div className="divider my-4" />

        <div className="text-[12px] font-medium text-slate-500 mb-2">已完成</div>
        <ul className="space-y-1.5 text-[13px] text-slate-700">
          {["前后端通信打通", "SQLite 建库与初始数据", "一键启动脚本", "设置页（作息/规则/领域/AI）", "备份与导出"].map(
            (t) => (
              <li key={t} className="flex items-start gap-2">
                <Check size={12} className="text-emerald-500 mt-[3px] shrink-0" />
                {t}
              </li>
            )
          )}
        </ul>

        {props.note && (
          <p className="text-[12px] text-slate-500 mt-4 leading-relaxed">{props.note}</p>
        )}
      </Card>
    </div>
  );
}
