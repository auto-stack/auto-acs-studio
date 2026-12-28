# ACS-19 · 新项目生成、已有工程合并与授权执行门禁规范

- **状态**：active（由 `auto-acs-studio` `PLAN-005` 交付）
- **契约版本**：`acs.studio.codegen/1`、`acs.studio.merge/1`、`acs.studio.exec-gate/1`
- **入口**：`scripts/acs_project_gen.py` 与 ACS Studio 应用内 `HandleProj*` 动作

## 1. 新项目生成（`acs.studio.codegen/1`）

- 仅接受通过完整结构、安全（禁止嵌入凭据/令牌/宿主绝对路径/可执行脚本）、无环与端点类型/作用域校验的 `acs.studio.draft/1` 草稿。
- 确定性输出 AutoUI 工程文件：`pac.at`、`src/front/app.at`、`src/front/store.at`、`src/back/api.at`、`README.md` 与 `.acs-studio-lock.json`。
- `scaffold-preview` 绝对零触盘；`apply --mode scaffold` 遇到非空目标目录立即以 `target_not_empty` 拒绝，绝不静默覆盖。
- 每个生成文件均通过 `// @acs-managed:start:<block_id>` 与 `// @acs-managed:end:<block_id>` 界定受管区块，并在 `.acs-studio-lock.json` 记录各区块 SHA-256 指纹。

## 2. 已有工程合并预览与用户修改保护（`acs.studio.merge/1`）

- `merge-preview` 绝对零触盘，对比当前目标文件与拟写入受管区块：
  - **受管区外用户代码**：必须逐字节完整保留。
  - **受管区内用户修改**：若文件当前受管区块 SHA-256 与 `.acs-studio-lock.json` 记录不一致（或缺失配对标记/缺失锁文件而文件已存在），一律标记为冲突（`conflict_reason` 明确指出受影响文件与区块），`apply --mode merge` 以 `merge_conflict_protected` 拒绝写入且零变更。
  - **路径与符号链接安全**：严拒路径穿越（`..`）、NUL/控制字符以及目标目录内任何指向外部的符号链接（`symlink_rejected`）。
- 写入前自动在 `<target_dir>/.acs-backup/<tx_id>/` 保存受影响文件原件与 SHA-256 清单，并采用临时文件 + `os.replace` 原子替换。
- `rollback` 核验备份清单中每个文件的 SHA-256 后逐字节恢复原文件并移除本次事务新建文件。

## 3. 显式授权真实执行门禁（`acs.studio.exec-gate/1`）

- **默认关闭**：`real_execution_enabled` 缺省恒为 `false`；未显式开启时任何真实执行调用返回 `real_exec_disabled` 且零副作用。
- **导入草稿零自动执行**：`origin == "imported"` 的草稿仅作为数据，严拒自动执行（`imported_draft_no_auto_exec`），且严禁携带或继承创建者的授权凭据（`inherited_grant_forbidden`）。
- **一次性目标绑定确认**：落盘 `apply` 与真实执行 `exec-gate` 均需通过 `issue-confirm` 签发一次性 SHA-256 `confirm_digest`，绑定 `(mode, caller, target, plan_digest, scopes)`。预览后任意改动均导致 `stale_plan_digest`，重放已消费摘要返 `confirm_already_used`。
- **撤权/取消即停**：执行链路每一步前复核取消与撤权状态，命中即刻中止后续全部步骤并输出无敏感内容的审计记录。
