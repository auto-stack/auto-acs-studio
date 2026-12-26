---
roadmap_id: ACS-18B
plan_id: PLAN-004
status: archived
feature_name: acs-studio-flows
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-acs-studio/PLAN-003"]
supersedes_spec_components: []
new_spec_components: ["docs/specs/acs-studio/flows.md"]
touched_goals: ["ACS-18B"]
affects: [auto-acs-studio/flows]
current_step: 3
total_steps: 3
---

# [PLAN-004] ACS-18B · 事件连线、模拟试跑与草稿交换

## 0. 变更摘要

v0.6 实施计划 r1 · auto-acs-studio 主办。[本仓计划](README.md) · [跨仓登记与交接](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) · [交付范围](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-18)

## 1. 目标

用户能把操作连接成可解释的有序流程，安全查看每一步样本结果，保存后在另一版本重新打开并处理不兼容项。

## 2. 架构方案

用可独立存储的页面布局、操作节点和字段映射描述组合。校验后仅交给内置样本执行器。导入与试跑分开，导入不执行，失败时保留原稿。

## 3. 技术栈

AutoUI 编辑器、Auto 的类型和版本检查、内存样本解释器、受限的本地文件读写及版本化 JSON。无脚本求值、外部插件加载或实际服务调用。

## 4. 需求分析与背景调查

[设计 12 §3～5](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md) 和 [离线原型](https://github.com/auto-stack/auto-os/blob/main/docs/design/prototypes/acs.html) 展示五条示意流程。原型 `acs-design-sample/1` 主要保存顺序和布局，无法表达完整字段映射、资源寿命和权限。正式草稿须有独立版本及兼容说明。原型步数和字节上限仅供对照，不能直接当作产品契约。

依据[应用设计 §3～4](../design/01-acs-studio.md)、[体系设计 11 §9](https://github.com/auto-stack/auto-os/blob/main/docs/design/11-autoos-capability-system.md#capability-directory) 与 [AutoOS 设计 12](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md)。按 [AutoOS 6035a25 · ACS-18B §0～10](https://github.com/auto-stack/auto-os/blob/6035a25fef459c9ae641c23b40801c7f4813ab10/docs/plans/acs-studio/ACS-18B-flows.md) 登记。产品仓 `ada26d8` 只有 README 与应用设计，尚无可运行工程或[已交付规范](../specs/README.md)。本轮仅授权立项、登记与提交推送。

**直接前置**为 [ACS-18A · auto-acs-studio/PLAN-003](003-acs-studio-bricks.md)。接收实例标识、布局、事件与回调的生命周期约定。**下游**为 [ACS-RC · auto-os/PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md)。交付 PLAN-001～004 的同版产品提交、依赖锁、离线资源、三条样本和草稿往返记录。由 AutoOS 汇合设置与官网，验证真实安装、断网、升级及回滚。

实施与复审按[仓规](../../AGENTS.md)在 Spark Linux ARM64 的 `~/autostack/auto-acs-studio` 独立主检出 `main` 顺序进行。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块中开发。M4～M8 的 AACE 仅在 Spark 验证，按 [M8.5 分站安排](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 和 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance) 交接。系统注册、预装与真实桌面联验归 [AutoOS PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md)。

## 5. 详细设计

1. 选择输出字段和输入槽，支持断开重接、无 UI 操作和仅布局草稿。记录实例、操作与接口版本、顺序、字段类型、空值、大小、来源、权限需求和临时资源寿命。先限定有序无环流程。目标版本、作用域或必填字段不符时指出具体端点。
2. 提供截图 → 剪贴板 → 笔记 → 通知、快查 → 笔记、下载 → 文件定位三条内置模板。执行时逐步显示输入、结果、错误和可供诊断的步骤记录。内置模板绑定随包的版本化样本契约，不依赖本机提供方。真实提供方未安装或未获权时如实提示，模拟结果不改变真实状态。使用模拟权限和合成数据，取消、撤权或失败终止下游。旧回调失效，未知结果不自动重试写操作。
3. 只导出结构、引用和权限需求，不导出授权、业务正文、主机绝对路径或可执行载荷。限定文件大小、节点与深度。导入先解析到临时模型，重算兼容性，缺少样本契约或字段不兼容时标出节点并禁止试跑，允许修复。损坏或未知格式不覆盖当前草稿。
4. 键盘可连接、断开和重接。截图样本以图片附件收存，通知只接收完成状态和获准目标引用。快查需显式选择释义、来源及目标，未命中或缺权不得建笔记。下载成功仅向定位步骤交接有效的样本文件引用。草稿保存格式版本、目标组合、能力键、操作与接口版本、实例与布局、映射、权限需求及样本引用。原型文件仅可显式无损转换或明确拒绝。工程生成、工程改写和真实业务执行保留给候选 ACS-19。

### 规范增量

- SD-01 · 前置计划的页面布局尚不能表达操作流程或交换草稿。拟在产品仓新增 `docs/specs/acs-studio/flows.md`。记录按字段连线、样本执行状态机、取消和撤权语义，以及草稿导入、导出与版本兼容。对应 AC-01～03。

**文档回填。** 交付时按实测结果更新[应用设计](../design/01-acs-studio.md)和[ACS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center)的交付证据。执行进度只在本计划维护。

## 6. 测试设计

以下命令均从本仓根目录执行，测试脚本与夹具由 §8 新增。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · `python3 tests/studio_flows.py --case graph`。真实交互连接、断开、重接并重排布局。图片接 URL、同为文本但作用域不同、环、缺字段、失效文件引用均定位到端点并禁止运行。
- V-02 · `python3 tests/studio_flows.py --case simulate`。在未安装真实提供方的会话中逐步比对三条模板的固定输入输出，同时核对真实可用性不变。注入查词未命中、下载失败、取消、撤权、迟到回调和重复点击。核对步骤计数，真实网络、服务、剪贴板、截图、通知及业务文件的操作均为零。
- V-03 · `python3 tests/studio_flows.py --case exchange`。分别将纯布局、纯操作、混合草稿导出、清空、重启、导入，比较规范化布局与字段映射。用缺样本契约、旧版本、原型格式、超限、损坏文件和夹带授权的样本验证错误定位、原稿保护和零自动执行。

**补充断言。** V-01 用同型不同来源、空值和超限字段验证拒绝。V-02 检查通知载荷、附件与释义来源，过期引用不触发定位，未知写结果及重绘不重提。V-03 分别测试冻结上限及刚超限的输入，核对失败前后原文件字节和编辑模型不变。

同一输入分别核对适用的 Vue、VM 和目标宿主实际采用的 AV、A2R、独立窗口或 RQ 路径。记录工具链、包和宿主版本。已退役、不支持或未实测的组合列明依据和缺口，原型或首帧不能代替交互验证。

## 7. 验收标准

work 逐项提交验证结果，review 独立复核，merge 按冻结提交确认下游采用与规范落地。

- AC-01 · 正确映射可重接，任何不兼容的节点均可定位，布局变化不破坏流程。（V-01）
- AC-02 · 三条流程可重放，失败停止且无实际业务副作用。（V-02）
- AC-03 · 三类草稿可独立保存且跨会话等价，缺项可修复，导入不会继承权限或执行。（V-03）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 在 `src/front/pages/composer.at` 加入事件与字段选择器，新增 `src/front/flows/graph.at` 和 `tests/studio_flows.py` 的映射、类型与版本反例。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 新增 `src/front/flows/simulator.at`、`resources/samples/`，按运行标识和顺序执行内置样本，接入逐步记录、停止、取消和撤权。V-02 / AC-02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/flows/draft.at`，在 `src/back/api.at` 限定用户选择的草稿文件读写，实现先校验再替换与往返对照。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · [原始范围与验收基线](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-18B-flows.md)，2026-12-26 按 §4 交接稿转入本仓，保留三项任务与正反例。
- 2026-12-26 · `stage: new` · `plan_id: PLAN-004` · `roadmap_id: ACS-18B` · `plan_revision: 1` · `outcome: pass` · `next: 待 auto-acs-studio/PLAN-003 交付并获实施授权后进入 work T-01`。仅完成正式立项，未执行、未复审、未发行。
- 2026-12-26 · `stage: work` · `plan_id: PLAN-004` · `roadmap_id: ACS-18B` · `plan_revision: 1` · `outcome: execution_done` · 完成 T-01～T-03 与 SD-01（`docs/specs/acs-studio/flows.md`）。交付 `resources/samples/flow-samples.json`（`acs.samples/1` 三条内置模板）、`src/front/flows/{graph,simulator,draft}.at`、`src/front/components/flow_panel.at`、`src/back/api.at` 受限草稿读写（`acs_load_flow_samples`/`acs_export_draft`/`acs_import_draft`，冻结上限 32768B / 16 节点 / 24 连线 / 深度 8，明确拒绝原型 `acs-design-sample/1` 与凭据/授权/宿主路径/脚本）及 `tests/studio_flows.py`。`next: review`。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-004` · `roadmap_id: ACS-18B` · `plan_revision: 1` · `commit: 1645e154684fd464c7bc5ac868c0f6c1a0d6a6a6` · `outcome: needs_fix` · 独立复审提出 F-01（`FlowPanel` 渲染 `draft_status` 与纯布局导出稳定落盘）、F-02（边 `nullable`/`max_bytes`/`ttl_sec` 无 trap 校验）、F-03（导出端统一全量安全扫描）。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-004` · `roadmap_id: ACS-18B` · `plan_revision: 1` · `commit: e9077295dc1433f71bf97e58761047b8d4c4fda3` · `outcome: pass` · 独立复审确认 F-01～F-03 全部关闭；`tests/studio_flows.py --case all` 21/21 PASS（`116.21s`，0 overruns）、`studio_guides.py --case offline` 4/4 PASS、`studio_window.py --case boot` 2/2 PASS、对抗复核 0 VM trap。详录见 [plan-004.md](../../reviews/plan-004.md)。
- 2026-12-26 · `stage: merge` · `plan_id: PLAN-004` · `roadmap_id: ACS-18B` · `plan_revision: 1` · `outcome: archived` · 落地报告 [plan-004.md](../../reports/plan-004.md) 与规范 [flows.md](../../specs/acs-studio/flows.md)，归档至 `docs/plans/archive/004-acs-studio-flows.md`，解除 `auto-os/PLAN-116` 产品前置依赖。

## 10. 待澄清事项

T-01 由 Studio 负责人冻结正式草稿版本、资源上限和原型导入策略。无损转换无法证明时明确拒绝原型格式，原文件必须保留。
