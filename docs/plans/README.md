# 实施计划

[产品首页](../../README.md) · [应用设计](../design/01-acs-studio.md) · [跨仓登记与交接](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) · [归档](archive/) · [规范](../specs/README.md)

## v0.6 应用计划

Spark 于 2026-12-26 在 [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) 登记下列四案，共 12 项任务。表中为登记时点，执行状态以各案正文为准。

| 路线与正式计划 | 名称 | 直接前置 | 下游 | 登记状态 |
|---|---|---|---|---|
| [ACS-17A · PLAN-001](archive/001-acs-studio-app.md) | 独立 AutoUI 应用与离线图鉴 | [ACS-16A · auto-os/PLAN-114](https://github.com/auto-stack/auto-os/blob/main/docs/plans/archive/114-acs-release-catalog.md) | [ACS-17B · PLAN-002](archive/002-acs-studio-guides.md) | archived · 3/3 (`17619a1`) |
| [ACS-17B · PLAN-002](archive/002-acs-studio-guides.md) | 五种接入指南与可验证示例 | [ACS-17A · PLAN-001](archive/001-acs-studio-app.md) | [ACS-18A · PLAN-003](archive/003-acs-studio-bricks.md) | archived · 3/3 (`32190fc`) |
| [ACS-18A · PLAN-003](archive/003-acs-studio-bricks.md) | 真实 Brick 预览与页面拼装 | [ACS-17B · PLAN-002](archive/002-acs-studio-guides.md) | [ACS-18B · PLAN-004](archive/004-acs-studio-flows.md) | archived · 3/3 (`34258b7`) |
| [ACS-18B · PLAN-004](archive/004-acs-studio-flows.md) | 事件连线、模拟试跑与草稿交换 | [ACS-18A · PLAN-003](archive/003-acs-studio-bricks.md) | [ACS-RC · auto-os/PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md) | archived · 3/3 (`e907729`) |
| [ACS-19 · PLAN-005](archive/005-acs-studio-project-codegen.md) | 新项目脚手架生成、已有工程合并预览与授权执行门禁 | [ACS-18B · PLAN-004](archive/004-acs-studio-flows.md) | 独立工程集成与目标宿主签收 | archived · 3/3 (`70aab53`) |
| [ACS-16 · PLAN-006](archive/006-acs-studio-v06-rc2-sync.md) | 同步 `v0.6.0-rc2` 21 项能力目录与离线接入指南 | [ACS-16 · auto-os/PLAN-149](https://github.com/auto-stack/auto-os/blob/main/docs/plans/archive/149-acs-release-catalog-v06-rc2.md)、[ACS-19 · PLAN-005](archive/005-acs-studio-project-codegen.md) | AutoOS 组合 pin 升级与四端联合对账 | archived · 3/3 |

[AutoOS PLAN-115](https://github.com/auto-stack/auto-os/blob/main/docs/plans/115-acs-local-discovery.md) 和 PLAN-001 并行交换导航样本。PLAN-004 汇总四案同版成果，与 PLAN-115 和 [auto-lang/PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md) 一起交给 AutoOS PLAN-116。应用 ID 与端口由 PLAN-001 核对，本轮没有系统装配。

## 取号与修订

在 Spark 主检出 `main` 同步后，从仓根运行 `bash scripts/new-plan.sh <kebab-case-slug>`。脚本独占核对活动与归档编号，在 `docs/plans/` 创建 `<NNN>-<slug>.md`，同时推进记录下一个可用编号的 `.next-id`。编号至少三位。失败时核对工作区和历史，保留已存在的文件。脚本不会提交。新稿与取号簿须同次提交。

保留 v2 frontmatter，`plan_id` 用 `PLAN-NNN`，`roadmap_id` 指路线，`lead_repo` 指主办仓。直接前置按 `仓名/PLAN-NNN` 写入 `depends_on`，协作或样本交换单列。初稿 `plan_revision: 1`，`status: drafting`，`current_step: 0`。范围、依赖、验收或规范增量有语义变化时升修订号，更新日期，§9 保留旧结论并标记失效证据。纯进度和证据更新不升修订号。

## 执行合同

- §0～4 写明目标、架构、技术、已确认设计、路线、现有规范、实测基线、直接依赖和授权边界。
- §5 明确入口、兼容与失败行为。在“规范增量”逐项写 `SD-*`、目标路径、前后行为及对应 `AC-*`。无变化说明原因。路线回填单列。
- §6～7 为每个 `AC-*` 提供 `V-*`、平台、命令、样本、反例和可观测结果。计划中的新命令须标明尚未执行。
- §8 每个任务独占一行 `- [ ] T-01 · owner_stage: work · 依赖 …`，列路径、输出、验证与验收编号。`total_steps` 和 `current_step` 分别等于任务数和实际完成数。
- §9 按阶段记录计划号、修订、提交、结果与交接。§10 列未决事项、责任人和解除条件。执行与归档遵循[仓规](../../AGENTS.md)。
