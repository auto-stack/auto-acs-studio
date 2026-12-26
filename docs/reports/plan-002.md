# Delivery Report: PLAN-002 (ACS-17B · 五种接入指南与可验证示例)

- **计划**：[PLAN-002](../plans/archive/002-acs-studio-guides.md)（`ACS-17B` · `plan_revision: 1`）
- **交付日期**：2026-12-26
- **交付平台**：Spark Linux ARM64（独立主检出 `~/autostack/auto-acs-studio`，分支 `main`）
- **功能与修复提交**：`a08ccc2194688a694c332df780c817fbf8a0fddb`、`32190fc3cebe4d34c3bea3cbb5e203bbca24c5d5`
- **复审记录**：[plan-002.md](../reviews/plan-002.md)（Round-2 `pass`）

## 1. 交付产物

- **离线五栏指南目录**：`resources/guides/guides-catalog.json`（Schema `acs.guides/1`，11 项能力 × 5 种接入方式 `service` / `static_link` / `dynamic_link` / `ape` / `ui_brick`，核对 `downloads`、`quick-lookup`、`settings`、`install` 与真实 APE 扩展 `editor.syntax/v1`，含 `snippet_sha256` 与 `snippet_rt_hash` 摘要）。
- **离线完整性与隐私校验器**：`scripts/verify_guides.py`（五栏结构、目标/版本/权限/ABI/扩展点资格计算、摘要防篡改、本地路径与凭据扫描）。
- **可复验示例与拒绝夹具**：
  - `tests/examples/downloads_service_readonly.py`（隔离只读 `downloads.fpack/1` Service 正反例）
  - `tests/examples/downloads_brick_sample/`（挂载真实 `downloadsfp` `FpDownloadButton` + `FpDownloadProgress` 的独立样本，通过无头 Weston ACE 与 `gen-vue` 验证）
  - `tests/examples/reject_cases.json`（ABI、权限、缺扩展点、旧版本、跨架构拒绝用例）
- **Studio 运行时与界面**：`src/back/api.at::acs_load_guides`、`src/front/store.at`、`src/front/pages/guides.at`、`src/front/pages/detail.at`、`src/front/app.at`（离线加载、版本校验、运行时防篡改与隐私拦截、宿主切换、键盘导航刷新与隔离剪贴板逐字复制）。
- **现行规范（SD-01）**：[docs/specs/acs-studio/guides.md](../specs/acs-studio/guides.md)。

## 2. 验证结果

- `python3 scripts/verify_guides.py`：PASS（11 capabilities × 5 modes）
- `python3 tests/studio_guides.py --case all`：7/7 PASS（`15.09s`，0 overruns）
- `python3 tests/studio_window.py --case boot`：1/1 PASS（`5.85s`，0 overruns）
- `audit_autoui.py`：35 style recipes，0 dead，0 zombie `dark_mode`
- 独立对抗重放：6/6 PASS（`GUIDES_VERSION_MISMATCH`、`GUIDES_DIGEST_MISMATCH`、`GUIDES_PRIVACY_REJECTED`、`GUIDES_CORRUPTED`、`GUIDES_SCHEMA_INVALID`）

## 3. 下游交接（PLAN-003 / ACS-18A）

已锁定并验证 `downloadsfp`（`../auto-get/src/front/components`）与 `lookupfp`（`../auto-lookup/src/front/components`）的真实导出清单、宿主限制与 `FpTaskView` / `FpLookupPanel` 契约，解除 `auto-acs-studio/PLAN-003` 前置阻塞。
