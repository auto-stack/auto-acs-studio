# PLAN-005 交付报告 · ACS-19 新项目生成、已有工程合并预览与授权执行门禁

- **状态**：`archived`（独立审查 Round-3 `pass`）
- **路线项**：`ACS-19`
- **验证平台**：Spark Linux ARM64（NVIDIA DGX Spark）
- **关联提交**：实现 `30df08d` → Round-1 修复 `e76a672` → Round-2 修复 `19916da`

## 1. 交付摘要

1. **核心确定性引擎与 CLI（`scripts/acs_project_gen.py`）**：
   - `acs.studio.codegen/1`：从已校验的 `acs.studio.draft/1` 确定性生成完整可构建 AutoUI 工程（`pac.at`、`src/back/api.at`、`src/front/store.at`、`src/front/app.at`、`README.md`、`.acs-studio-lock.json`），带 `// @acs-managed:start:<id>` / `end:<id>` 受管标记与 SHA-256 锁清单；`scaffold-preview` 零触盘；非空目录以 `TARGET_NOT_EMPTY` 拒绝；解码后递归安全过滤拦截 Unicode 转义密钥/路径/可执行载荷与 `INHERITED_GRANT_FORBIDDEN`。
   - `acs.studio.merge/1`：`merge-preview` 零触盘输出逐文件 unified diff，精确逐字节保留受管区外用户代码（含 CRLF）；受管区内用户改动或标记/锁损坏一律报 `MERGE_CONFLICT_PROTECTED` 拒绝覆写；`apply` 按锁文件最后写入顺序落盘、写入前建立 `0700`/`0600` `.acs-backup/<tx_id>/` SHA-256 快照，部分写入失败自动无损回滚；`rollback` 校验调用方归属、撤权状态、相对路径边界与备份哈希后逐字节恢复。
   - `acs.studio.exec-gate/1`：默认关闭（`REAL_EXEC_DISABLED`），导入草稿严禁自动执行（`IMPORTED_DRAFT_NO_AUTO_EXEC`）；`fcntl.flock` 排他锁保护一次性目标绑定 `confirm_digest` 账本（含 `nonce` 防篡改，8 并发严格仅 1 胜出）；按拓扑 DAG 顺序执行，每步实时复核取消与撤权并记录单调审计序号。
2. **ACS Studio 原生应用集成**：交付 `src/front/flows/project_gen.at`、`src/back/api.at`（`acs_preview_project_merge` 核验锁文件 schema 与 4 份受管文件顺序标记）、`src/front/store.at` 与 `src/front/app.at`（`HandleProjPreviewScaffold`、`HandleProjPreviewMerge`、`HandleProjSetExecGate`、`HandleProjRequestApply`，`DraftImport` 永久锁定 `origin="imported"` 且编辑图谱自动失效旧预览）。
3. **规范与端到端验真**：交付 [docs/specs/project-codegen-and-merge.md](../specs/project-codegen-and-merge.md) 与 `tests/studio_project_gen.py`（V-01..V-07）。

## 2. 验证结果（Spark Linux ARM64）

- `tests/studio_project_gen.py --case all`：**5/5 PASS**（生成工程实跑 `auto-ui-tool gen-vue` 生成 `useAppStore.ts` + 实跑无头 Weston Wayland ACE 原生窗口启动并响应状态更新）。
- 既有 ACS Studio 回归套件（`studio_window.py`、`studio_guides.py`、`studio_bricks.py`、`studio_flows.py`）：全量验证无退化。
- 独立对抗审查（Round-3，`19916da`）：**`pass`**（0 P0 / 0 P1 / 0 P2）。

## 3. 诚实边界

- Spark Linux ARM64 已验证工程生成、真实 `auto-ui-tool gen-vue` 代码生成、无头 Wayland ACE 原生窗口运行、合并差异/冲突保护/回滚与授权门禁；
- Windows AMD64 与 Aunix 实机窗口及真实下游系统写操作签收保持目标宿主边界。
