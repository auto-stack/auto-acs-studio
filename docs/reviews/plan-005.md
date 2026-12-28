# PLAN-005 独立审查记录（ACS-19 · 新项目生成、合并预览与授权执行门禁）

- **审查对象**：`auto-acs-studio` `PLAN-005`（`scripts/acs_project_gen.py`、`src/front/flows/project_gen.at`、`src/back/api.at`、`src/front/store.at`、`src/front/app.at`、`tests/studio_project_gen.py`）
- **审查方式**：独立子代理源码审计 + 隔离临时目录 CLI 与无头 Wayland ACE 实窗对抗探针

## Round 1（`30df08d`）

- **结论**：`needs_fix`（6 P0 / 5 P1 / 5 P2）
- **主要问题**：
  - **P0-1**：`rollback` 未拒绝对路径并缺少调用方归属/撤权校验。
  - **P0-2**：确认账本缺少 `fcntl.flock` 排他锁，8 并发请求出现一次性确认双花。
  - **P0-3**：安全过滤仅扫原始文本，可被 JSON Unicode 转义绕过；缺 `INHERITED_GRANT_FORBIDDEN`；未拦截 `\x0b`/`\u2028` 分隔符与 `layout.instances` 非法字段；`merge` 缺少输出安全复检。
  - **P0-4**：未检父目录/悬挂符号链接及 `--ledger`/`exec-gate --draft` 路径穿越。
  - **P0-5**：Studio `.at` 侧 `impl_preview_project_merge` 未核验锁文件与全部 4 份受管文件顺序标记；`DraftImport` 未锁定 `proj_origin="imported"`；`ProjSetExecGate` 允许非 `enable` 前缀或覆写 `origin`。
  - **P0-6**：`apply` 先写 `.acs-studio-lock.json` 且失败未自动回滚导致后续合并锁死。
  - **P1/P2**：DAG 拓扑顺序、每步实时撤权复检、`--cancel-at-step 0`、CRLF 逐字节保留、异常转 JSON、`0700`/`0600` 备份权限、脚手架回滚清理空目录、锁文件指纹入 `plan_digest`、单调 `audit_seq`。

## Round 2（`e76a672`）

- **结论**：`needs_fix`（0 P0 / 2 P1 / 1 P2）
- **剩余问题**：`has_path_hazard(".", allow_abs=False)` 空元组索引越界（R2-1）；只读子目录失败时自动回滚尝试写未修改路径触发未捕获 `PermissionError`（R2-2）；补齐 `FlowConnect`/`FlowDisconnect`/`FlowReconnect`/`FlowClear` 预览失效清理（R2-3）。

## Round 3（`19916da`）

- **结论**：**`pass`**（**0 P0 / 0 P1 / 0 P2**）
- **复测结果**：全部 Round-1 与 Round-2 缺陷均通过实测对抗探针闭环；`tests/studio_project_gen.py --case all` 5/5 PASS（15.6s），含 8 并发确认严格仅 1 胜出、`.` 路径拒接、只读子目录部分写入自动回滚 `rolled_back=True`、CRLF 逐字节保留与 Studio 实窗 `DraftImport` 来源永久锁定。
