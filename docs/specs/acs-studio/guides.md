# Spec: ACS Studio 五种接入指南与可验证示例

状态：已交付（[PLAN-002](../../plans/archive/002-acs-studio-guides.md) · ACS-17B · `32190fc` · Spark Linux ARM64 ACE / Vue 双轨实测）
前置依赖：[ACS Studio 离线图鉴与独立应用契约](gallery.md)（PLAN-001）

## 1. 五栏接入矩阵与可运行判定（AC-01）

随包离线指南清单位于 `resources/guides/guides-catalog.json`（Schema `acs.guides/1`），与 `resources/catalog/v0.6.0-rc1/acs-catalog.public.json` 的全部 11 项能力逐一对齐，每项均完整枚举五种接入方式：`service`、`static_link`、`dynamic_link`、`ape`、`ui_brick`。

- **五类明确状态**：`verified`（已验证可运行）、`host_only`（限特定宿主）、`not_provided`（未提供）、`unverified`（未核实）、`design_sample`（设计示例）。缺少入口时必须给出原因与替代路径，绝不伪造签名。
- **四个首批核对领域与一项已交付 APE 扩展**：
  1. `downloads`（`auto-get`）：`downloads.fpack/1` 只读/受管 Service、`auto-get-download` Rust 源依赖（区分于预编译静态库与 Auto 模块）、`downloadsfp`（`FpDownloadButton` / `FpDownloadProgress` / `FpDownloadList` / `FpTaskView`）UI Brick，以及 `ui.status/v1` APE 只读设计示例。
  2. `quick-lookup`（`auto-lookup`）：`quick-lookup.fpack/1` Windows AMD64 已验证 Service（区分 `not_found` 与 `source_unavailable`）、`lookupfp`（`FpLookupPanel`）UI Brick。
  3. `settings`（`auto-os-config`）：`autoos.settings/1` 宿主守护、`auto-os-config-back` `rlib` / Plan 061 `cdylib` 宿主专用动态加载边界（非通用 SDK）、`ui.settings/v1` APE 自动派生设置表单。
  4. `install`（`auto-man`）：`auto.install/1` 宿主特权安装、`auto-man-install` Rust 源依赖（显式标注 `rust_source_dep`）、`tool.command/v1` AutoMan APE 扩展、`installfp`（Spark 未核实）。
  5. 真实已交付 APE 扩展（`editor.syntax/v1` 挂载于 `syslog` 诊断/扩展条目，引用 `auto-lang/docs/specs/ace-migration/ape-host.md`）：完整覆盖 `ape.plugin/v2`、授权、激活、撤权、更新与回滚生命周期。

## 2. 示例复验与拒绝条件（AC-02）

- 可复验示例位于 `tests/examples/`：
  - `downloads_service_readonly.py`：隔离回环只读 `downloads.fpack/1` Service 合约示例（含正例与 `400 unsupported_version`、`403 permission_denied` 反例）。
  - `downloads_brick_sample/`：干净锁定 `downloadsfp` 挂载真实 `FpDownloadButton` 与 `FpDownloadProgress` 的独立 AutoUI 样本（通过无头 Weston 原生 ACE 窗口与 `gen-vue` 双轨验证，零网络/业务写入）。
- 拒绝夹具位于 `tests/examples/reject_cases.json`，通过 `scripts/verify_guides.py::evaluate_entry_eligibility` 核验：不兼容 ABI、缺权限（`ape.permission`）、缺扩展点（`ape.compatibility`）、旧版本（`version_mismatch`）、跨平台/错架构（`target_mismatch`）与被篡改摘要（`snippet_digest_mismatch`）一律撤下 `runnable` 标识，同时保留文档可读性。

## 3. 离线可读、隔离复制与隐私边界（AC-03）

- `src/back/api.at::acs_load_guides` 仅从随包路径（或受检测试覆盖 `ACS_STUDIO_GUIDES_PATH`）离线加载 `acs.guides/1`，拒绝 `..` 路径遍历、非 `.json` 文件、畸形结构、本机绝对路径（`/home/`、`/Users/`、`C:\`、`D:/`、`file://`）及凭据占位值（`Bearer `、`ghp_`、`sk-`、`AKIA`）。
- `src/front/pages/guides.at` 提供目标宿主切换（`ace-desktop` / `autoedit` / `automan`）、五栏切换、来源/限制/错误处理/检查表展示与显式用户触发的“Copy Snippet”按钮；复制仅写入隔离剪贴板状态（`isolated_clipboard`），与展示片段逐字一致，不读取个人剪贴板，不产生任何业务动作。

## 4. 验证入口

- `python3 tests/studio_guides.py --case matrix`（V-01）
- `python3 tests/studio_guides.py --case examples`（V-02）
- `python3 tests/studio_guides.py --case offline`（V-03）
- `python3 tests/studio_guides.py --case all`
