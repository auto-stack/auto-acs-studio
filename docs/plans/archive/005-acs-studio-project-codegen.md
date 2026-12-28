---
roadmap_id: ACS-19
plan_id: PLAN-005
status: archived
feature_name: acs-studio-project-codegen
author: [antigravity]
created_at: 2026-12-28
updated_at: 2026-12-28
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: [auto-acs-studio/PLAN-004, auto-os/PLAN-116]
supersedes_spec_components: []
new_spec_components: [docs/specs/project-codegen-and-merge.md]
touched_goals: [ACS-19]
affects: [scripts/acs_project_gen.py, src/front/flows/project_gen.at, src/back/api.at, src/front/store.at, src/front/app.at, tests/studio_project_gen.py]
current_step: 3
total_steps: 3
---

# [PLAN-005] ACS-19 · 新项目脚手架生成、已有工程合并预览与授权执行门禁

## 0. 变更摘要

落实 [ACS 路线图](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center) 与 [01-acs-studio.md](../design/01-acs-studio.md) 预留的 **ACS-19** 方向：从经过校验的 `acs.studio.draft/1` 草稿生成**真实可构建可运行的 AutoUI 工程**、对已有工程提供**零落盘合并差异预览与受管区用户修改保护**（含原子备份与无损回滚），并建立**默认关闭、目标绑定确认、导入草稿禁自动执行的显式授权真实执行门禁**。

## 1. 目标

1. **可构建工程生成（`acs.studio.codegen/1`）**：由已校验无环且类型兼容的 `acs.studio.draft/1` 确定性生成完整 AutoUI 工程（`pac.at`、`src/front/app.at`、`src/front/store.at`、`src/back/api.at`、`README.md`、`.acs-studio-lock.json`），不含凭据、宿主绝对路径或可执行注入，且生成的工程在 Spark Linux ARM64 上真实通过 `auto-ui-tool gen-vue` 与独立无头 Wayland ACE 原生窗口启动验真。
2. **已有工程合并差异预览与用户修改保护（`acs.studio.merge/1`）**：预览阶段零触盘，输出逐文件统一 diff；通过 `// @acs-managed:start:<id>` / `// @acs-managed:end:<id>` 与 `.acs-studio-lock.json` SHA-256 哈希严格保护用户代码，受管区外代码逐字节保留，受管区内若检测到用户手工改动则报 `merge_conflict_protected` 拒绝覆盖；写入前建立 `.acs-backup/<tx_id>/` 完整快照并支持无损回滚。
3. **显式授权真实执行门禁（`acs.studio.exec-gate/1`）**：默认关闭（`real_execution_enabled = false`）；导入草稿严禁自动执行或继承创建者授权；所有落盘写入与真实操作必须持有一次性、绑定 `(mode, caller, target, plan_digest, scopes)` 的 SHA-256 确认摘要；撤权或取消立即中止下游步骤，审计零正文零凭据泄露。
4. **ACS Studio 应用原生集成**：在 `src/front/flows/project_gen.at`、`src/back/api.at`、`src/front/store.at`、`src/front/app.at` 接入 ACS-19 预览、合并检查与默认关闭的执行门禁状态机，保持既有 `PLAN-001`–`PLAN-004` 全部四套测试 100% 通过。

## 2. 架构方案

- 核心确定性引擎与 CLI：`scripts/acs_project_gen.py`（纯 Python 标准库，提供 `scaffold-preview`、`merge-preview`、`issue-confirm`、`apply`、`rollback`、`exec-gate` 六个子命令）。
- AutoUI 应用内嵌预览与门禁：`src/front/flows/project_gen.at` + `src/back/api.at`（`acs_preview_project_merge`）+ `src/front/store.at` + `src/front/app.at`。
- 端到端验真：`tests/studio_project_gen.py`（V-01..V-06，覆盖生成物真实编译+Wayland 启动、合并差异与冲突保护、原子回滚、执行门禁与导入草稿拦截、Studio 实窗集成）。

## 3. 验收标准与测试（V-01..V-06）

- **V-01**：有效 `acs.studio.draft/1` 生成的工程通过 `scaffold-preview`（零触盘）→ `issue-confirm` → `apply` 落盘，随后实跑 `auto-ui-tool gen-vue` 与 headless Weston Wayland ACE 窗口渲染成功；无效/带环/含凭据或路径泄露的草稿被拒绝且零落盘。
- **V-02**：对已有工程添加自定义用户代码（受管区外），升级草稿后 `merge-preview` 零触盘输出准确 unified diff，`apply` 后用户代码逐字节完整保留且升级后的工程仍通过 `auto-ui-tool gen-vue`。
- **V-03**：手工修改受管区内代码后，`merge-preview` 报告冲突，`apply` 以 `merge_conflict_protected` 拒绝覆写且原文件零变更；目标目录存在符号链接或路径穿越一律拒绝。
- **V-04**：确认摘要防篡改与防重放——预览后修改草稿或目标文件导致 `stale_plan_digest` 拒绝，重放已消费摘要返 `confirm_already_used`；`rollback` 校验备份 SHA-256 清单后逐字节恢复合并前状态。
- **V-05**：`exec-gate` 默认关闭（`real_exec_disabled`）；导入草稿严拒自动执行（`imported_draft_no_auto_exec`）且拒绝继承创建者授权；缺少目标绑定确认摘要或撤权立即中止下游步骤，审计零敏感正文。
- **V-06**：ACS Studio 原生 ACE 窗口实测 `HandleProjPreviewScaffold`、`HandleProjPreviewMerge`、`HandleProjSetExecGate` 与 `HandleProjRequestApply`，且既有 `studio_window.py` / `studio_guides.py` / `studio_bricks.py` / `studio_flows.py` 全量回归通过。

## 4. 执行步骤

- [x] T-01 · owner_stage: work · 实现 `scripts/acs_project_gen.py` 与 `docs/specs/project-codegen-and-merge.md`（V-01..V-05）
- [x] T-02 · owner_stage: work · 集成 `src/front/flows/project_gen.at`、`src/back/api.at`、`src/front/store.at`、`src/front/app.at`（V-06）
- [x] T-03 · owner_stage: work · 编写并跑通 `tests/studio_project_gen.py` 与既有 4 套 Studio 回归，完成独立对抗审查与归档（Round-3 `pass`）
