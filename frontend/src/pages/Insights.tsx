import { PageHeader } from "../components/ui";
import PhaseNotice from "../components/PhaseNotice";

export default function Insights() {
  return (
    <div className="animate-in">
      <PageHeader
        title="生活数据"
        description="不追求完成率。同时观察：计划是否过载、休息是否足够、时间花在哪里。"
      />
      <PhaseNotice
        phase="Phase 7"
        title="数据分析将在 Phase 7 交付"
        intro="所有图表都基于你真实记录的数据；没有数据时显示空状态引导，不会用假数据填充。"
        features={[
          "每周各领域时间分配",
          "任务完成趋势与延期趋势",
          "临时任务占比（评估工作是否被打断）",
          "计划耗时 vs 实际耗时对比",
          "学习与休息时间变化",
          "睡眠 / 精力 / 压力趋势（自愿记录）",
        ]}
        acceptance={[
          "图表数据来自真实记录",
          "可切换时间范围",
          "手机上可正常查看",
        ]}
        note="预计耗时的偏差会用来帮你校准估时，不会用来评价你。"
      />
    </div>
  );
}
