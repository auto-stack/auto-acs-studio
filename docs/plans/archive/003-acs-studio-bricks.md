---
roadmap_id: ACS-18A
plan_id: PLAN-003
status: archived
feature_name: acs-studio-bricks
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-acs-studio/PLAN-002"]
supersedes_spec_components: []
new_spec_components: ["docs/specs/acs-studio/bricks.md"]
touched_goals: ["ACS-18A"]
affects: [auto-acs-studio/bricks]
current_step: 3
total_steps: 3
---

# [PLAN-003] ACS-18A · 真实 Brick 预览与页面拼装

## 0. 变更摘要

v0.6 实施计划 r1 · auto-acs-studio 主办。[本仓计划](README.md) · [跨仓登记与交接](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) · [交付范围](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-18)

## 1. 目标

用户能在同一窗口切换一项能力的多种真实 UI 形态，把不同产品的 Brick 放入页面，调整布局并验证交互。

## 2. 架构方案

构建时引用已核实的组件。用 Studio 提供的样本模型及事件接收器替换真实业务回调，布局实例与能力操作分开保存。仅展示有明确来源的变体。

## 3. 技术栈

AutoUI 原生页面、产品 `package.at` 和 `pac.at` 依赖别名、前端实例状态与合成输入。测试覆盖真实窗口和用户事件。

## 4. 需求分析与背景调查

`../auto-get/src/front/components/package.at` 与 [AutoLookup 组件声明](https://github.com/auto-stack/auto-lookup/blob/main/src/front/components/package.at) 的包名均为 `fpack`，命名空间分别为 `downloads`、`lookup`。区分 `pac.at` 依赖名 `downloadsfp`、`lookupfp`。下载列表 `../auto-get/src/front/components/fp_download_list.at` 从 `back.api` 引用 `FpTaskView`，可对照 `../auto-explorer/src/back/api.at`。快查面板由属性和宿主回调驱动。Spark 当前无 AutoLookup 兄弟检出，T-01 按提供方版本核实 `../auto-lookup/src/front/components/` 的真实导出和锁定来源。`../auto-ui/crates/auto-ui-compiler/src/ui_gen/rust.rs` 的 A2R 生成器对 HTML5 拖放有编译限制，不能直接移植原型处理器。

依据[应用设计 §3](../design/01-acs-studio.md)、[体系设计 11 §9](https://github.com/auto-stack/auto-os/blob/main/docs/design/11-autoos-capability-system.md#capability-directory) 与 [AutoOS 设计 12](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md)。按 [AutoOS 6035a25 · ACS-18A §0～10](https://github.com/auto-stack/auto-os/blob/6035a25fef459c9ae641c23b40801c7f4813ab10/docs/plans/acs-studio/ACS-18A-bricks.md) 登记。产品仓 `ada26d8` 只有 README 与应用设计，尚无可运行工程或[已交付规范](../specs/README.md)。本轮仅授权立项、登记与提交推送。

**直接前置**为 [ACS-17B · auto-acs-studio/PLAN-002](002-acs-studio-guides.md)。接收下载和快查的导出清单、版本及宿主限制。**下游**为 [ACS-18B · PLAN-004](004-acs-studio-flows.md)。交付可序列化的实例布局、事件与样本回调，明确解绑时点。

实施与复审按[仓规](../../AGENTS.md)在 Spark Linux ARM64 的 `~/autostack/auto-acs-studio` 独立主检出 `main` 顺序进行。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块中开发。M4～M8 的 AACE 仅在 Spark 验证，按 [M8.5 分站安排](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 和 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance) 交接。系统注册、预装与真实桌面联验归 [AutoOS PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md)。

## 5. 详细设计

1. 先验证多包解析、锁定版本、组件依赖和无业务后端的挂载能力。同窗加载 `FpDownloadButton`、`FpDownloadProgress`、`FpDownloadList` 与 `FpLookupPanel`，保留既有导出。若组件自行发起业务请求，先由提供方补可注入的样本接口。
2. 将真实导出、同一组件属性变体和纯示意分别标注。测试可支持的紧凑、完整、空、忙、失败和只读状态。用实例 ID 隔离属性、事件及订阅。切换、删除和关闭都要解绑，迟到事件不得更新新实例。
3. 从图鉴加入拼装台，在工具栏、主区、侧栏和浮层中选择兼容槽位。允许按钮与键盘添加、换区、重排、移除和撤销。重排不改变业务连线。不可容纳的尺寸给出具体原因。鼠标拖拽为可选增强。
4. 窗口明确标注“模拟”。未安装业务提供方时仍用锁定的真实组件和样本回调演示。替换实例时核对实例与订阅代次，重排保留绑定，删除前指出受影响的连线，撤销后不能双重订阅。

### 规范增量

- SD-01 · 前置计划只展示静态资料。拟在产品仓新增 `docs/specs/acs-studio/bricks.md`。从静态形态说明扩展到真实多包挂载、样本交互、实例隔离和可序列化的页面布局。对应 AC-01～03。

**文档回填。** 交付时按实测结果更新[应用设计](../design/01-acs-studio.md)和[ACS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center)的交付证据。执行进度只在本计划维护。

## 6. 测试设计

以下命令均从本仓根目录执行，测试脚本与夹具由 §8 新增。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · `python3 tests/studio_bricks.py --case packages`。用干净锁定的包构建真实窗口，核对实际符号与组件事件。同名包不可相互遮盖，故意缺少 `FpTaskView`、缺包或锁错版本必须明确失败，不能以效果图顶替。
- V-02 · `python3 tests/studio_bricks.py --case lifecycle`。放两份相同组件，切换下载按钮、进度、列表和快查状态，删除后回放迟到事件。比对实例计数、订阅和回调，关闭后恢复基线。网络和业务提交增量为零。
- V-03 · `python3 tests/studio_bricks.py --case layout`。键盘独立完成加入、换区、上移、撤销和删除，再以指针复现。窄窗和错误槽位保持可操作，重排前后实例标识和已有绑定相同。

**补充断言。** V-01 从锁文件和挂载事件反查两个实际来源。V-02 在无业务提供方的会话验证操作只落到对应样本实例。V-03 比较删除提示、撤销后回调次数和焦点，键盘路径不得依赖拖放。

同一输入分别核对适用的 Vue、VM 和目标宿主实际采用的 AV、A2R、独立窗口或 RQ 路径。记录工具链、包和宿主版本。已退役、不支持或未实测的组合列明依据和缺口，原型或首帧不能代替交互验证。

## 7. 验收标准

work 逐项提交验证结果，review 独立复核，merge 按冻结提交确认下游采用与规范落地。

- AC-01 · 同窗运行来自两个实际包的组件，下载至少三种形态可切换，来源能核对。（V-01）
- AC-02 · 真实组件独立响应样本，卸载回收，不能写入业务数据。（V-02）
- AC-03 · 单靠键盘也能构建可恢复布局，错误槽位不会吞掉原实例。（V-03）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 在 `pac.at` 固定两套实际依赖，在 `src/back/api.at` 核对并适配 `FpTaskView` 的字段及样本转换，新增 `src/front/bricks/registry.at` 及 `tests/studio_bricks.py`，先做同窗挂载实验。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 新增 `src/front/bricks/preview.at`、`src/front/bricks/samples.at`，接入属性、样本回调、生命周期与拒绝访问的断言。V-02 / AC-02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/pages/composer.at` 和 `src/front/bricks/layout.at`，实现布局、焦点、撤销与可存储实例模型，交给 ACS-18B。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · [原始范围与验收基线](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-18A-bricks.md)，2026-12-26 按 §4 交接稿转入本仓，保留三项任务与正反例。
- 2026-12-26 · `stage: new` · `plan_id: PLAN-003` · `roadmap_id: ACS-18A` · `plan_revision: 1` · `outcome: pass` · `next: 待 auto-acs-studio/PLAN-002 交付并获实施授权后进入 work T-01`。仅完成正式立项，未执行、未复审、未发行。
- 2026-12-26 · `stage: work` · `plan_id: PLAN-003` · `roadmap_id: ACS-18A` · `plan_revision: 1` · `outcome: execution_done` · 完成 T-01～T-03 与 SD-01（`docs/specs/acs-studio/bricks.md`）。在 `pac.at` 同时固定 `downloadsfp`（`auto-get@0b49579`）与 `lookupfp`（`auto-lookup@536787c`），于 `src/back/api.at` 落地 27 字段 `FpTaskView`、锁定校验 `acs_verify_brick_locks` 与样本适配器 `acs_sample_download_tasks`，交付 `resources/bricks/brick-locks.json`、`src/front/bricks/{registry,samples,preview,layout}.at`、`src/front/pages/composer.at` 与 `tests/studio_bricks.py`。实测：`tests/studio_bricks.py --case all` 11/11 PASS（0 overruns）、`tests/studio_window.py --case boot` PASS、`audit_autoui.py` 0 死样式 / 0 重复内联样式。`next: review`。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-003` · `roadmap_id: ACS-18A` · `plan_revision: 1` · `commit: 7496ed9df57c221777d07d3aa32667290b84b8c2` · `outcome: needs_fix` · 独立复审提出 F-01（子组件按钮/Brick 回调转发）、F-02（多实例 `FpDownloadList` 共享任务列表隔离）、F-03（`gen-vue` 组件产出路径）、F-04（空 `exports[].file` 校验）。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-003` · `roadmap_id: ACS-18A` · `plan_revision: 1` · `commit: 34258b78439db7ac9a6e894aaf0bb1cf37eaaf42` · `outcome: pass` · 独立复审确认 F-01～F-04 全部关闭；`tests/studio_bricks.py --case all` 15/15 PASS（`69.09s`，0 overruns）、`studio_window.py --case boot` 2/2 PASS（`9.49s`）、`gen-vue` 7 个组件完整产出零失效导入、6 项对抗锁篡改全部拦截。详录见 [plan-003.md](../../reviews/plan-003.md)。
- 2026-12-26 · `stage: merge` · `plan_id: PLAN-003` · `roadmap_id: ACS-18A` · `plan_revision: 1` · `outcome: archived` · 落地报告 [plan-003.md](../../reports/plan-003.md) 与规范 [bricks.md](../../specs/acs-studio/bricks.md)，归档至 `docs/plans/archive/003-acs-studio-bricks.md`，解除 `PLAN-004` 前置依赖。

## 10. 待澄清事项

T-01 由 Studio、AutoUI 和提供方确认两个同名包的解析及样本注入。出现工具链或组件缺口时登记到责任仓，修复并重放后再宣称真实预览可用。
