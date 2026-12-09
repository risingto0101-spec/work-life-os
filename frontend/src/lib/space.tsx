import React, { createContext, useCallback, useContext, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { currentSpace, setCurrentSpace, Space } from "./api";

/**
 * 空间上下文。
 * 切换空间时必须让所有列表重新取数——后端是按 X-Space 过滤的，
 * 只改本地状态而不重新请求，屏幕上就会留着上一个空间的数据。
 */
type SpaceCtx = {
  space: Space;
  switchTo: (next: Space) => void;
};

const Ctx = createContext<SpaceCtx>({ space: "life", switchTo: () => {} });

export const SPACE_META: Record<Space, { label: string; hint: string; accent: string }> = {
  life: { label: "LifeOS", hint: "生活空间", accent: "text-slate-700" },
  work: { label: "WorkOS", hint: "工作空间", accent: "text-slate-700" },
};

export function SpaceProvider(props: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [space, setSpace] = useState<Space>(currentSpace());

  const switchTo = useCallback(
    (next: Space) => {
      if (next === space) return;
      setCurrentSpace(next);
      setSpace(next);
      // 换空间 = 换一整套数据，全部作废重取
      qc.invalidateQueries();
    },
    [space, qc]
  );

  return <Ctx.Provider value={{ space, switchTo }}>{props.children}</Ctx.Provider>;
}

export function useSpace() {
  return useContext(Ctx);
}
