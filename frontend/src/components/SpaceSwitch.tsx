import React from "react";
import { Briefcase, Home } from "lucide-react";
import { Space, Space as SpaceType } from "../lib/api";
import { SPACE_META, useSpace } from "../lib/space";

const ICONS: Record<SpaceType, React.ReactNode> = {
  life: <Home size={13} />,
  work: <Briefcase size={13} />,
};

/** 顶栏空间开关。两个空间数据完全隔离，切换等于换一整套数据。 */
export default function SpaceSwitch(props: { compact?: boolean }) {
  const { space, switchTo } = useSpace();

  return (
    <div className="inline-flex items-center rounded-lg bg-slate-100 border border-slate-300 p-0.5" role="tablist" aria-label="空间切换">
      {(["life", "work"] as Space[]).map((key) => {
        const meta = SPACE_META[key];
        const active = space === key;
        return (
          <button
            key={key}
            role="tab"
            aria-selected={active}
            data-space={key}
            onClick={() => switchTo(key)}
            className={
              "h-7 px-2.5 rounded-md text-[12px] font-medium flex items-center gap-1.5 transition " +
              (active
                ? "bg-white text-indigo-700 shadow-sm"
                : "text-slate-600 hover:text-slate-900 hover:bg-white/70")
            }
            title={meta.hint}
          >
            {ICONS[key]}
            {meta.label}
            {!props.compact && (
              <span className={"text-[11px] font-normal hidden sm:inline " + (active ? "text-slate-600" : "text-slate-500")}>
                {meta.hint}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
