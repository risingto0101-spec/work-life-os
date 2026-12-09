import React, { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  BarChart3,
  CalendarDays,
  LayoutDashboard,
  ListChecks,
  Menu,
  NotebookPen,
  Settings as SettingsIcon,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import SpaceSwitch from "./SpaceSwitch";
import { SpaceProvider } from "../lib/space";

const NAV = [
  { to: "/", label: "今日", icon: LayoutDashboard, end: true },
  { to: "/tasks", label: "任务", icon: ListChecks },
  { to: "/calendar", label: "日历", icon: CalendarDays },
  { to: "/projects", label: "项目", icon: Target },
  { to: "/ai", label: "AI 助手", icon: Sparkles },
  { to: "/review", label: "复盘", icon: NotebookPen },
  { to: "/insights", label: "数据", icon: BarChart3 },
  { to: "/settings", label: "设置", icon: SettingsIcon },
];

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="h-full flex flex-col bg-ink-900 text-slate-300">
      <div className="px-5 pt-5 pb-4 flex items-center gap-2.5">
        <div className="w-8 h-8 rounded-[10px] bg-indigo-600 flex items-center justify-center">
          <span className="text-white font-bold text-[15px] tracking-tight">L</span>
        </div>
        <div className="leading-tight">
          <div className="text-[15px] font-semibold text-white tracking-tight">Work-Life OS</div>
          <div className="text-[11px] text-slate-400">个人生活管理</div>
        </div>
      </div>

      <nav className="flex-1 px-2.5 py-2 space-y-0.5 overflow-y-auto">
        {NAV.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                "group flex items-center gap-2.5 h-9 px-3 rounded-lg text-[13px] transition relative " +
                (isActive
                  ? "bg-white/[0.10] text-white font-medium"
                  : "text-slate-300 hover:text-white hover:bg-white/[0.06]")
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span className="absolute left-0 top-1/2 -translate-y-1/2 h-4 w-[2.5px] rounded-r bg-indigo-400" />
                  )}
                  <Icon size={16} className={isActive ? "text-indigo-300" : "text-slate-300 group-hover:text-white"} />
                  {item.label}
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="px-4 py-4 border-t border-white/[0.08]">
        <div className="text-[11px] text-slate-400 leading-relaxed">
          <div>v2.1.0 · 空间判定</div>
          <div className="mt-0.5 text-slate-400">数据保存在本机</div>
        </div>
      </div>
    </div>
  );
}

function LayoutInner() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const today = new Date();
  const weekCn = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"][today.getDay()];
  const dateText =
    today.getFullYear() + "年" + (today.getMonth() + 1) + "月" + today.getDate() + "日 " + weekCn;

  const current = NAV.find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)));

  return (
    <div className="h-full flex bg-[var(--bg)]">
      {/* 桌面侧栏 */}
      <aside className="hidden lg:block w-[228px] shrink-0 border-r border-black/20">
        <SidebarContent />
      </aside>

      {/* 移动抽屉 */}
      {open && (
        <div className="lg:hidden fixed inset-0 z-40">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <div className="absolute left-0 top-0 bottom-0 w-[248px]">
            <SidebarContent onNavigate={() => setOpen(false)} />
            <button
              onClick={() => setOpen(false)}
              className="absolute -right-11 top-4 w-9 h-9 rounded-lg bg-white/90 flex items-center justify-center text-slate-600"
            >
              <X size={18} />
            </button>
          </div>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 shrink-0 bg-white/90 backdrop-blur border-b border-line flex items-center px-4 lg:px-7 gap-3 sticky top-0 z-30">
          <button
            className="lg:hidden w-9 h-9 -ml-1.5 rounded-lg hover:bg-slate-100 flex items-center justify-center text-slate-700"
            onClick={() => setOpen(true)}
          >
            <Menu size={19} />
          </button>
          <div className="text-[13px] text-slate-600 hidden sm:block">{dateText}</div>
          <div className="sm:hidden text-[13px] text-slate-700 font-medium">{current?.label}</div>
          <div className="flex-1" />
          <SpaceSwitch />
          <span className="badge bg-slate-100 text-slate-700 hidden md:inline-flex">V2 · 视觉升级</span>
          <span className="badge bg-emerald-50 text-emerald-700">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
            本机运行
          </span>
        </header>

        <main className="flex-1 overflow-y-auto overflow-x-hidden">
          <div className="max-w-[1180px] mx-auto px-4 lg:px-7 py-6 lg:py-7">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

export default function Layout() {
  return (
    <SpaceProvider>
      <LayoutInner />
    </SpaceProvider>
  );
}
