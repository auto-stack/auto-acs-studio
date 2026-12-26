# Review: PLAN-004 (ACS-18B · 事件连线、模拟试跑与草稿交换)

- **计划**：`auto-acs-studio/PLAN-004`（`plan_revision: 1`）
- **路线**：`ACS-18B`
- **最终审查提交**：`e9077295dc1433f71bf97e58761047b8d4c4fda3`（首轮 `1645e154684fd464c7bc5ac868c0f6c1a0d6a6a6`）
- **结论**：`pass`（Round-2 独立复审通过，F-01～F-03 全部关闭）

## 1. 首轮发现与闭环

| 编号 | 摘要 | 复审状态 |
|---|---|---|
| F-01 | `src/front/components/flow_panel.at` 渲染 `draft:<status>` 徽章并确保导出后视图与证据快照稳定落盘；纯布局导出覆盖 `FpDownloadButton` / `FpDownloadList` / `FpLookupPanel` 全部通过 | 已关闭 |
| F-02 | `src/front/store.at::DraftImport` 在 `json.parse` 前对 `flow.edges[]` 的 `nullable`（精确布尔）与 `max_bytes` / `ttl_sec`（精确整数，拒绝浮点与科学计数法）执行无 trap 校验；5 组对抗夹具 0 VM trap | 已关闭 |
| F-03 | `src/front/store.at::DraftExport` 与 `DraftImport` 统一执行全量大小写不敏感安全扫描（凭据/授权/主机路径/可执行载荷），命中即返 `DRAFT_SECURITY_REJECTED` 且不写盘 | 已关闭 |

## 2. 独立复审实测结果

| 验证项 | 结果 | 耗时 | 门禁（`<= 10.000s`/用例） |
|---|---|---|---|
| `python3 tests/studio_flows.py --case all` | 21/21 PASS | `116.2133s`（单用例 `2.9228s`～`7.5260s`） | 0 overruns |
| `python3 tests/studio_guides.py --case offline` | 4/4 PASS | `18.7157s`（单用例 `2.9902s`～`9.7061s`） | 0 overruns |
| `python3 tests/studio_window.py --case boot` | 2/2 PASS | `10.6117s`（`4.5363s` / `6.0720s`） | 0 overruns |
| `audit_autoui.py` | PASS（60 recipes, 0 dead, 0 zombie `dark_mode`, 0 repeated inline styles） | <0.2s | OK |
| 对抗复核（图边缺项/自环/三节点环、草稿缺失/错型/超限/原型/安全、ACS-19 边界、Vue 导入图） | 全部通过（0 VM trap） | — | OK |

## 3. 验收标准与规范增量

- **AC-01 / AC-02 / AC-03**：全部满足。
- **SD-01**：`docs/specs/acs-studio/flows.md` 与已落地实现一致；无 ACS-19 范围越界。
