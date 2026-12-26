# Spec: ACS Studio 真实 Brick 预览与页面拼装

状态：已交付（[PLAN-003](../../plans/archive/003-acs-studio-bricks.md) · ACS-18A · `34258b7` · Spark Linux ARM64 ACE / Vue 双轨实测）
前置依赖：[ACS Studio 五种接入指南与可验证示例](guides.md)（PLAN-002）

## 1. 双包锁定与同窗真实挂载（AC-01）

- `pac.at` 通过独立依赖别名固定两套同名（`name: "fpack"`）真实组件包，消除遮蔽冲突：
  - `dep downloadsfp { path: "../auto-get/src/front/components" }`（`fpack@0.1.0`，`namespace: "downloads"`，导出 `FpDownloadButton`、`FpDownloadProgress`、`FpDownloadList`，宿主契约 `back.api:FpTaskView`）
  - `dep lookupfp { path: "../auto-lookup/src/front/components" }`（`fpack@0.1.0`，`namespace: "lookup"`，导出 `FpLookupPanel`）
- `src/back/api.at` 提供与 `auto-explorer/src/back/api.at` 及 `fp_download_list.at` 对齐的 27 字段 `FpTaskView` 契约、只读样本适配器 `acs_sample_download_tasks`，以及锁定清单校验 `acs_verify_brick_locks`（核对 `resources/bricks/brick-locks.json`）。
- 缺少 `FpTaskView`、缺包、版本不匹配或命名空间冲突一律明确报错（`BRICK_PACKAGE_MISSING` / `BRICK_VERSION_MISMATCH` / `BRICK_SHADOW_CONFLICT`），绝不以伪造效果图顶替。
- `src/front/bricks/registry.at` 将**真实导出**（`real_export`）、**属性变体**（`prop_variant`）与**纯示意占位**（`schematic_placeholder`）明确分离标注。

## 2. 样本回调、多实例隔离与代次解绑（AC-02）

- `src/front/bricks/preview.at` 在同一窗口渲染 `FpDownloadButton`、`FpDownloadProgress`、`FpDownloadList` 与 `FpLookupPanel`，始终显著显示“模拟 · Simulated”标识。
- 支持六类样本状态切换：`compact`、`full`、`empty`、`busy`、`failed`、`readonly`，全部由 `src/front/bricks/samples.at` 与 `acs_sample_download_tasks` 提供，零网络请求、零真实业务写入。
- 每个画布实例按唯一 `instance_id` 与单调递增订阅代次 `sub_gen` 隔离状态；两个相同组件各自独立响应事件。
- 替换组件、删除实例或关闭预览立即解除订阅（关闭后 `active_subscriptions` 归零），命中旧 `instance_id@sub_gen` 的迟到事件一律丢弃并计入 `stale_dropped`，绝不污染存活或新建实例。

## 3. 键盘完整布局、槽位校验与可序列化模型（AC-03）

- `src/front/pages/composer.at` 与 `src/front/bricks/layout.at` 不依赖 HTML5 拖放，完整支持键盘与按钮双向操作：加入实例、焦点切换（Prev/Next）、槽位移动（`toolbar` / `main` / `sidebar` / `overlay`）、上下重排、删除前影响连线提示、确认删除、撤销与窄窗模式。
- 不兼容槽位或尺寸（例如将 `FpDownloadList` 放入 `toolbar`，或在 `sidebar` 中切换 `FpDownloadList` 为 `full` 表格模式）返回明确错误原因，保持原实例、槽位与绑定不被吞没。
- 重排完整保留 `instance_id` 与已有 `bindings`；撤销按新代次重绑，确保活跃订阅数严格等于存活实例数，绝不双重订阅。
- 导出 `acs.studio.layout/1` JSON 结构交接给下游 `PLAN-004`（`ACS-18B`）。

## 4. 验证入口

- `python3 tests/studio_bricks.py --case packages`（V-01）
- `python3 tests/studio_bricks.py --case lifecycle`（V-02）
- `python3 tests/studio_bricks.py --case layout`（V-03）
- `python3 tests/studio_bricks.py --case all`
