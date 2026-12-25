# 实施计划

[产品首页](../../README.md) · [应用设计](../design/01-acs-studio.md) · [跨仓登记与交接](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) · [归档](archive/) · [规范](../specs/README.md)

## 取号与修订

在 Spark 主检出 `main` 同步后，从仓根运行 `bash scripts/new-plan.sh <kebab-case-slug>`。脚本独占核对活动与归档编号，在 `docs/plans/` 创建 `<NNN>-<slug>.md`，同时推进记录下一个可用编号的 `.next-id`。编号至少三位。失败时核对工作区和历史，保留已存在的文件。脚本不会提交。新稿与取号簿须同次提交。

保留 v2 frontmatter，`plan_id` 用 `PLAN-NNN`，`roadmap_id` 指路线，`lead_repo` 指主办仓。直接前置按 `仓名/PLAN-NNN` 写入 `depends_on`，协作或样本交换单列。初稿 `plan_revision: 1`，`status: drafting`，`current_step: 0`。范围、依赖、验收或规范增量有语义变化时升修订号，更新日期，§9 保留旧结论并标记失效证据。纯进度和证据更新不升修订号。

## 执行合同

- §0～4 写明目标、架构、技术、已确认设计、路线、现有规范、实测基线、直接依赖和授权边界。
- §5 明确入口、兼容与失败行为。在“规范增量”逐项写 `SD-*`、目标路径、前后行为及对应 `AC-*`。无变化说明原因。路线回填单列。
- §6～7 为每个 `AC-*` 提供 `V-*`、平台、命令、样本、反例和可观测结果。计划中的新命令须标明尚未执行。
- §8 每个任务独占一行 `- [ ] T-01 · owner_stage: work · 依赖 …`，列路径、输出、验证与验收编号。`total_steps` 和 `current_step` 分别等于任务数和实际完成数。
- §9 按阶段记录计划号、修订、提交、结果与交接。§10 列未决事项、责任人和解除条件。执行与归档遵循[仓规](../../AGENTS.md)。
