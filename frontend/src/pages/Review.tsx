import { PageHeader } from "../components/ui";
import PhaseNotice from "../components/PhaseNotice";

export default function Review() {
  return (
    <div className="animate-in">
      <PageHeader
        title="复盘"
        description="每天 10 分钟收尾，每周 20–30 分钟复盘。目的是调整节奏，不是给自己打分。"
      />
      <PhaseNotice
        phase="Phase 8"
        title="收尾与复盘将在 Phase 8 交付"
        intro="关键规则：未完成的任务不会自动被塞进第二天，而是进入「待安排」，由你决定去向。"
        features={[
          "工作收尾 5 问清单，10 分钟完成",
          "未完成事项整理为待安排列表",
          "每周复盘 6 个引导问题",
          "计划与实际对比（完成、延期、临时任务）",
          "AI 生成周报，可编辑后保存",
          "历史复盘可查询",
        ]}
        acceptance={[
          "收尾记录可保存可回看",
          "未完成任务不自动跳转次日",
          "周报可生成、编辑、保存",
        ]}
        note="睡眠与精力数据完全自愿记录，不填不影响任何功能。"
      />
    </div>
  );
}
