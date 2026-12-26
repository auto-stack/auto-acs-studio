# Review: PLAN-003 (ACS-18A · 真实 Brick 预览与页面拼装)

- **计划**：`auto-acs-studio/PLAN-003`（`plan_revision: 1`）
- **路线**：`ACS-18A`
- **最终审查提交**：`34258b78439db7ac9a6e894aaf0bb1cf37eaaf42`（首轮 `7496ed9df57c221777d07d3aa32667290b84b8c2`）
- **结论**：`pass`（Round-2 独立复审通过，F-01～F-04 全部关闭）

## 1. 首轮发现与闭环

| 编号 | 摘要 | 复审状态 |
|---|---|---|
| F-01 | 移除 `ComposerPage` 与 `BrickInstanceView` 中无效的 `on { emit .on_* }`，统一使用 AutoUI `on_<snake>` <-> `PascalCase` 转发；`frames[-1].actions` 零未解析动作，`clickmsg` 实测覆盖 `FpDownloadButton` / `FpDownloadList` / `FpLookupPanel` 与 `ComposerPage` 控件 | 已关闭 |
| F-02 | `src/back/api.at::acs_sample_download_bundle()` 提供四组不可变样本预设，在 `BrickInstanceView` 按实例标量 `state_mode` 隔离渲染；双 `FpDownloadList` 与跨 Brick 状态切换实测互不污染 | 已关闭 |
| F-03 | 将 `BrickInstanceView` 与 `BrickPreviewBanner` 落位于 `src/front/components/brick_preview.at`（纯辅助保留在 `src/front/bricks/preview.at`），`gen-vue` 完整产出全部 7 个 `.vue` 组件，零失效 `@/` 导入 | 已关闭 |
| F-04 | `impl_verify_brick_locks` 拒绝 `exports: []`、空 `symbol`、空/遍历/非 `.at` 文件名及缺失 `widget <sym>` 声明；6 项对抗篡改用例 6/6 拒绝、0 VM trap | 已关闭 |

## 2. 独立复审实测结果

| 验证项 | 结果 | 耗时 | 门禁（`<= 10.000s`/用例） |
|---|---|---|---|
| `python3 tests/studio_bricks.py --case all` | 15/15 PASS | `69.0903s`（单用例 `0.2185s`～`6.4995s`） | 0 overruns |
| `python3 tests/studio_window.py --case boot` | 2/2 PASS | `9.4862s`（`3.9573s` / `5.5252s`） | 0 overruns |
| `audit_autoui.py` | PASS（52 recipes, 0 dead, 0 zombie `dark_mode`, 0 repeated inline styles） | <0.2s | OK |
| HTML5 DnD 依赖检查 | 0 处 `draggable`/`ondrag*`/`ondrop` | <0.1s | OK |
| 对抗复核（槽位/状态拒绝、6 项锁篡改、双列表渲染隔离、Vue 导入图审计） | 全部通过 | — | OK |

## 3. 验收标准与规范增量

- **AC-01 / AC-02 / AC-03**：全部满足。
- **SD-01**：`docs/specs/acs-studio/bricks.md` 与已落地实现一致。
