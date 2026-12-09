/**
 * 开发路线图：只在这里维护一份。
 * 首页「开发进度」读它，别的页面需要展示阶段时也读它，避免写死后对不上。
 */

export type RoadmapItem = {
  name: string;
  done: boolean;
  /** 已完成的版本号，比如 v0.6 */
  version?: string;
};

export const ROADMAP: RoadmapItem[] = [
  { name: "Phase 1 基础框架", done: true, version: "v0.1" },
  { name: "Phase 2 任务系统", done: true, version: "v0.2" },
  { name: "Phase 3 日历规划", done: true, version: "v0.3" },
  { name: "Phase 4 项目目标", done: true, version: "v0.4" },
  { name: "Phase 5 AI 助手", done: true, version: "v0.5" },
  { name: "Phase 6 双空间隔离", done: true, version: "v0.6" },
  { name: "Phase 7 批量迁移与时间规则", done: true, version: "v0.7" },
  { name: "V2 视觉对比度升级", done: true, version: "v2.0" },
  { name: "V2.1 空间判定与 Carbon 色板", done: true, version: "v2.1" },
  { name: "Phase 8 收尾复盘", done: false },
  { name: "Phase 9 数据分析", done: false },
  { name: "Phase 10 发布交付", done: false },
];

/** 第一个未完成的阶段序号，用来标「下一步」；全部完成时返回 -1 */
export function nextPhaseIndex(): number {
  return ROADMAP.findIndex((p) => !p.done);
}
