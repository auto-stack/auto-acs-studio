# Spec: ACS Studio 事件连线、模拟试跑与草稿交换

状态：已交付（[PLAN-004](../../plans/archive/004-acs-studio-flows.md) · ACS-18B · `e907729` · Spark Linux ARM64 ACE / Vue 双轨实测）
前置依赖：[ACS Studio 真实 Brick 预览与页面拼装](bricks.md)（PLAN-003）

## 1. 按字段连线与严格静态校验（AC-01）

- `src/front/flows/graph.at` 定义有序无环流程（DAG），支持带 Brick 实例节点与无 UI Service 节点（`service_headless`），与页面布局（`acs.studio.layout/1`）独立存储，重排布局绝不破坏既有事件连线。
- 每次连接、断开或重接均执行端到端校验 `validate_flow_graph`，任一不兼容立即阻断试跑（`flow_runnable = false`）并精确定位到 `from_node.from_field->to_node.to_field`：
  - 字段类型不匹配（`EDGE_TYPE_MISMATCH`，如 `image_attachment` 误连 `url`）
  - 同类型但作用域不匹配（`EDGE_SCOPE_MISMATCH`）
  - 同类型但来源归属不匹配（`EDGE_SOURCE_MISMATCH`）
  - 可空输出直连非空必填输入（`EDGE_NULLABILITY_MISMATCH`）
  - 字段长度/体积超限（`EDGE_SIZE_EXCEEDED`）
  - 临时资源/文件引用已过期（`EDGE_TTL_EXPIRED`，`ttl_sec <= 0`）
  - 目标接口/操作版本不匹配（`EDGE_VERSION_MISMATCH`）
  - 缺节点或缺字段（`EDGE_NODE_MISSING` / `EDGE_FIELD_MISSING`）
  - 环检测（`GRAPH_CYCLE_DETECTED`）

## 2. 内置模板模拟试跑与安全边界（AC-02）

- 随包版本化样本契约位于 `resources/samples/flow-samples.json`（`schema: "acs.samples/1"`，`sample_contract_id: "acs.samples/1@0.6.0-rc1"`），内置三条标准模板：
  1. `screenshot_to_notify`（截图 → 剪贴板 → 笔记 → 通知）：图片以附件形态存入样本笔记，通知仅接收完成状态与获准目标引用（绝不携带原图数据）。
  2. `lookup_to_notes`（快查 → 笔记）：显式携带释义、来源与目标笔记本；`not_found` 或撤权时创建 0 条笔记。
  3. `download_to_reveal`（下载 → 文件定位）：仅在下载成功且样本文件引用未过期时触发定位；失败或引用过期立即停止。
- `src/front/flows/simulator.at` 仅在内存执行，零真实网络、服务、个人剪贴板、截屏、通知或业务文件写入，且不改变本机真实提供方可用性状态。
- 取消（`USER_CANCELLED`）、撤权（`PERMISSION_REVOKED`）、失败或不确定写结果（`WRITE_OUTCOME_UNCERTAIN`）立即停止下游，不确定写操作绝不自动重试（`auto_retries = 0`）；按单调 `run_id` 丢弃迟到回调，按幂等键去重重复点击。

## 3. 正式草稿交换与兼容边界（AC-03）

- 正式草稿格式为 `acs.studio.draft/1`（`src/front/flows/draft.at` + `src/back/api.at::{acs_export_draft,acs_import_draft}`），独立支持纯布局（`pure_layout`）、纯操作（`pure_flow`）与混合（`mixed`）三类草稿跨会话往返等价。
- 冻结资源上限：文件 `<= 32768` 字节、实例 `<= 16`、节点 `<= 16`、连线 `<= 24`、JSON 嵌套深度 `<= 8`。
- 先校验再替换：损坏、超限、原型 `acs-design-sample/1`（`DRAFT_PROTOTYPE_UNSUPPORTED`）或夹带授权/凭据/绝对路径/可执行载荷（`DRAFT_SECURITY_REJECTED`）一律拒绝，原文件字节与当前编辑模型保持不变。
- 缺少或未知 `sample_contract_id`、版本不匹配或节点不兼容的合法 `acs.studio.draft/1` 以修复模式载入编辑器，标出问题节点并禁用试跑直至用户修复；导入绝不自动触发试跑。
- 工程生成、工程改写与真实业务执行不属于本规范（保留给候选 `ACS-19`）。

## 4. 验证入口

- `python3 tests/studio_flows.py --case graph`（V-01）
- `python3 tests/studio_flows.py --case simulate`（V-02）
- `python3 tests/studio_flows.py --case exchange`（V-03）
- `python3 tests/studio_flows.py --case all`
