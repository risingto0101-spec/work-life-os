import React, { createContext, useCallback, useContext, useMemo, useState } from "react";
import { CheckCircle2, Info, XCircle } from "lucide-react";

type ToastKind = "success" | "error" | "info";
type ToastItem = { id: number; kind: ToastKind; text: string };

type ToastApi = {
  success: (text: string) => void;
  error: (text: string) => void;
  info: (text: string) => void;
};

const ToastContext = createContext<ToastApi>({
  success: () => undefined,
  error: () => undefined,
  info: () => undefined,
});

export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const push = useCallback((kind: ToastKind, text: string) => {
    const id = Date.now() + Math.random();
    setItems((prev) => [...prev, { id, kind, text }]);
    window.setTimeout(() => {
      setItems((prev) => prev.filter((t) => t.id !== id));
    }, 3200);
  }, []);

  const value = useMemo<ToastApi>(
    () => ({
      success: (text: string) => push("success", text),
      error: (text: string) => push("error", text),
      info: (text: string) => push("info", text),
    }),
    [push]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed z-50 bottom-5 right-5 flex flex-col gap-2 items-end pointer-events-none">
        {items.map((item) => (
          <div
            key={item.id}
            className="animate-in pointer-events-auto flex items-start gap-2.5 rounded-xl bg-white border border-[#c6c6c6] shadow-card px-3.5 py-2.5 max-w-sm"
          >
            {item.kind === "success" && <CheckCircle2 size={16} className="text-emerald-500 mt-0.5" />}
            {item.kind === "error" && <XCircle size={16} className="text-rose-500 mt-0.5" />}
            {item.kind === "info" && <Info size={16} className="text-slate-600 mt-0.5" />}
            <span className="text-[13px] text-slate-700 leading-relaxed">{item.text}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
