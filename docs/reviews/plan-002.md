# Review: PLAN-002 (ACS-17B · 五种接入指南与可验证示例)

- **计划**：`auto-acs-studio/PLAN-002`（`plan_revision: 1`）
- **路线**：`ACS-17B`
- **最终审查提交**：`32190fc3cebe4d34c3bea3cbb5e203bbca24c5d5`（首轮 `a08ccc2194688a694c332df780c817fbf8a0fddb`）
- **结论**：`pass`（Round-2 独立复审通过，F-01～F-04 全部关闭）

## 1. 首轮发现与闭环

| 编号 | 摘要 | 复审状态 |
|---|---|---|
| F-01 | 运行时 ACE 同步校验 `snippet_rt_hash` 篡改摘要与大小写不敏感本地路径/凭据（含等长原地篡改 `"owner"` -> `"admin"`、`API_KEY=secret123`、`C:/Users/dev/project`） | 已关闭 |
| F-02 | `downloads.service`、`downloads.static_link`、`quick-lookup.ui_brick`（`FpLookupPanel` 14 属性含 `on_submit_lookup`）、`install.static_link`（`InstallService::plan` / `Catalog` / `Inventory` / `PlanRequest` / `InstallError`）、`ape.plugin/v2`（`contributes = [{ point = "..." }]`）均与兄弟提供方真实代码核对一致 | 已关闭 |
| F-03 | `src/back/api.at::impl_load_guides` 强制校验 `expected_version`（返回 `GUIDES_VERSION_MISMATCH`），`src/front/store.at::LoadGuides` 使用无 trap `json.get`/`json.type_of` 结构校验五栏与已验证证据 | 已关闭 |
| F-04 | `src/front/app.at` 在 `KeyEnter`、`HandleReload`、`HandleLoadVersion` 后刷新当前指南模式内容 | 已关闭 |

## 2. 独立复审命令与实测耗时

| 验证项 | 结果 | 耗时 | 门禁（`<= 10.000s`/用例） |
|---|---|---|---|
| `python3 scripts/verify_guides.py` | PASS（11 capabilities × 5 modes） | <0.1s | OK |
| `python3 tests/studio_guides.py --case all` | 7/7 PASS | `15.0925s`（单用例 `0.0023s`～`6.0874s`） | 0 overruns |
| `python3 tests/studio_window.py --case boot` | 1/1 PASS | `5.8453s` | 0 overruns |
| `audit_autoui.py` | PASS（35 recipes, 0 dead, 0 zombie `dark_mode`） | <0.2s | OK |
| 6 项独立对抗 ACE 重放（`version_mismatch` / `same_len_tamper` / `upper_api_key` / `win_fwd_path` / `malformed_json` / `missing_modes`） | 6/6 PASS（`rc=0`, 0 VM traps, `st_guide_runnable=False`） | <10s | OK |

## 3. 验收标准与规范增量

- **AC-01 / AC-02 / AC-03**：全部满足。
- **SD-01**：`docs/specs/acs-studio/guides.md` 与已落地实现及测试入口一致。
