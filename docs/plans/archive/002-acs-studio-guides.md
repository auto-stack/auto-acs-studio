---
roadmap_id: ACS-17B
plan_id: PLAN-002
status: archived
feature_name: acs-studio-guides
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-acs-studio/PLAN-001"]
supersedes_spec_components: []
new_spec_components: ["docs/specs/acs-studio/guides.md"]
touched_goals: ["ACS-17B"]
affects: [auto-acs-studio/guides]
current_step: 3
total_steps: 3
---

# [PLAN-002] ACS-17B · 五种接入指南与可验证示例

## 0. 变更摘要

v0.6 实施计划 r1 · auto-acs-studio 主办。[本仓计划](README.md) · [跨仓登记与交接](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) · [交付范围](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-17)

## 1. 目标

应用作者可按目标宿主和工具链判断怎样接入能力，获得带版本、来源、错误处理与适用限制的接入材料。

## 2. 架构方案

为目录中的操作关联提供方维护的示例、组件和证据。把“存在实现”“宿主专用”“可由当前应用接入”“未核实”区分开。展示可复制片段和既有工程的接入清单。

## 3. 技术栈

AutoUI 详情页、离线示例资源、各提供方已有构建与测试入口，按实际 ABI 和扩展点分组。Studio 只展示经过核对的材料。

## 4. 需求分析与背景调查

在兄弟检出核对 `../auto-get/docs/specs/downloads-service.md`、`../auto-man/crates/auto-man-install/Cargo.toml`、`../auto-os-config/auto-os-config-back/Cargo.toml`、`../auto-lang/docs/specs/ace-migration/ape-host.md` 与 [AutoOS 快查契约](https://github.com/auto-stack/auto-os/blob/main/docs/specs/communication/quick-lookup-featurepack.md)。设置后端声明 `cdylib`、`rlib`，不保证有可独立分发的 SDK。实际接口、导出和可运行样例由提供方维护，本仓负责离线呈现与验证。

依据[应用设计 §2](../design/01-acs-studio.md)、[体系设计 11 §9](https://github.com/auto-stack/auto-os/blob/main/docs/design/11-autoos-capability-system.md#capability-directory) 与 [AutoOS 设计 12](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md)。按 [AutoOS 6035a25 · ACS-17B §0～10](https://github.com/auto-stack/auto-os/blob/6035a25fef459c9ae641c23b40801c7f4813ab10/docs/plans/acs-studio/ACS-17B-guides.md) 登记。产品仓 `ada26d8` 只有 README 与应用设计，尚无可运行工程或[已交付规范](../specs/README.md)。本轮仅授权立项、登记与提交推送。

**直接前置**为 [ACS-17A · auto-acs-studio/PLAN-001](001-acs-studio-app.md)。接收离线目录模型、目标选择与详情页入口。**下游**为 [ACS-18A · PLAN-003](003-acs-studio-bricks.md)。交付已核实的组件包、导出、宿主限制、版本及示例验证记录。

实施与复审按[仓规](../../AGENTS.md)在 Spark Linux ARM64 的 `~/autostack/auto-acs-studio` 独立主检出 `main` 顺序进行。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块中开发。M4～M8 的 AACE 仅在 Spark 验证，按 [M8.5 分站安排](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 和 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance) 交接。系统注册、预装与真实桌面联验归 [AutoOS PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md)。

## 5. 详细设计

1. 每项列出 Service、静态链接、动态链接、APE、UI Brick 五栏。按平台、宿主、版本、语言、目标架构与契约过滤。缺少入口则写明原因与现有替代路径，不生成虚构签名。
2. 下载或快查给出 Service 请求、身份、返回、错误和重试边界。AutoMan 标清源码依赖、Rust 库与独立静态制品的区别。设置给出经验证的宿主加载、ABI 和卸载限制。APE 以宿主已交付扩展点演示生命周期。下载与快查列出现有组件依赖、参数、事件及状态变体。
3. 只将通过同版正例和拒绝用例的示例标成已验证。其余标注宿主专用、未提供、未核实或设计示例。给出文件位置与复制内容，编译验证在隔离测试中完成。Studio 不加载示例二进制或执行复制内容。
4. 按能力键、操作、接口版本、提供方与目标组合追踪证据。Service 列出发现、作用域、未命中、取消与回执。静态链接区分源码、预编译库和语言模块，列出初始化与释放。动态链接核对制品、入口与不兼容处理。APE 列出授权、激活、撤销、更新与回滚。Brick 说明尺寸和宿主回调。随包保留依赖、导入、挂载、后端调用片段和工程检查表，证据过期仍可阅读，撤下可运行标识。

### 规范增量

- SD-01 · 前置计划仅交付图鉴定位，尚无逐目标验证的指南。拟在产品仓新增 `docs/specs/acs-studio/guides.md`。能力详情增加接入矩阵、来源与可运行条件。对既有 `Fp*` 与 `.fpack/1` 契约保留精确引用。对应 AC-01～03。

**文档回填。** 交付时按实测结果更新[应用设计](../design/01-acs-studio.md)和[ACS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center)的交付证据。执行进度只在本计划维护。

## 6. 测试设计

以下命令均从本仓根目录执行，测试脚本与夹具由 §8 新增。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · `python3 tests/studio_guides.py --case matrix`。逐项枚举五栏，核对下载、快查、设置、安装和一项已交付 APE 扩展。切换目标后禁用跨平台或宿主不匹配的入口。
- V-02 · `python3 tests/studio_guides.py --case examples`。在隔离环境按示例记录的命令从干净依赖构建、加载或调用，至少验证一次只读 Service 与一次真实 Brick。另验不兼容 ABI、拒绝权限、缺扩展点与旧版本，不能误标可运行。
- V-03 · `python3 tests/studio_guides.py --case offline`。断网从图鉴进入资料并复制，逐字段检查版本、出处、参数和错误。篡改样例摘要、混入本地路径与凭据占位测试值，必须撤下验证标识或拒绝打包。

**补充断言。** V-02 以同一示例分别替换目标架构、接口版本及授权，核对仅匹配组合保留可运行标识。V-03 仅用户主动复制才允许写入隔离剪贴板，复制结果与展示内容逐字一致，不读取个人剪贴板。

同一输入分别核对适用的 Vue、VM 和目标宿主实际采用的 AV、A2R、独立窗口或 RQ 路径。记录工具链、包和宿主版本。已退役、不支持或未实测的组合列明依据和缺口，原型或首帧不能代替交互验证。

## 7. 验收标准

work 逐项提交验证结果，review 独立复核，merge 按冻结提交确认下游采用与规范落地。

- AC-01 · 所有条目五种接入方式均有可解释结果，四个首批领域和一个真实 APE 扩展有来源。（V-01）
- AC-02 · 已验证的样例可重放，缺证或错误目标不会显示可直接使用。（V-02）
- AC-03 · 断网可读可复制，示例无个人数据，复制本身不产生业务动作。（V-03）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 在产品仓新增 `resources/guides/` 的条目清单与 `tests/studio_guides.py` 矩阵检查，和提供方核对公开接口及目标身份。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 制作 `tests/examples/` 的可复验工程和拒绝夹具，记录实际命令、宿主、版本和结果。验证失效时撤回可运行标识。V-02 / AC-02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/pages/guides.at`，从 `src/front/pages/detail.at` 接入目标选择、五栏、复制与限制说明，核验随包离线资源。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · [原始范围与验收基线](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-17B-guides.md)，2026-12-26 按 §4 交接稿转入本仓，保留三项任务与正反例。
- 2026-12-26 · `stage: new` · `plan_id: PLAN-002` · `roadmap_id: ACS-17B` · `plan_revision: 1` · `outcome: pass` · `next: 待 auto-acs-studio/PLAN-001 交付并获实施授权后进入 work T-01`。仅完成正式立项，未执行、未复审、未发行。
- 2026-12-26 · `stage: work` · `plan_id: PLAN-002` · `roadmap_id: ACS-17B` · `plan_revision: 1` · `outcome: execution_done` · 完成 T-01～T-03 与 SD-01（`docs/specs/acs-studio/guides.md`）。交付 `resources/guides/guides-catalog.json`（11 项能力 × 5 种接入方式，核对 downloads / quick-lookup / settings / install 及已交付 APE `editor.syntax/v1`）、`scripts/verify_guides.py`、`tests/examples/{downloads_service_readonly.py,downloads_brick_sample/,reject_cases.json}`、`src/front/pages/guides.at` 及 `src/back/api.at` 离线安全读取与隔离复制。实测：`python3 tests/studio_guides.py --case all` 6/6 PASS（`10.06s`，单用例 `0.002s`～`3.01s <= 10.000s`，0 超时）；`studio_window.py --case boot` 1/1 PASS；`audit_autoui.py` 0 死样式。`next: review`。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-002` · `roadmap_id: ACS-17B` · `plan_revision: 1` · `commit: a08ccc2194688a694c332df780c817fbf8a0fddb` · `outcome: needs_fix` · 独立复审提出 F-01（运行时摘要与隐私校验）、F-02（5 处真实签名修正）、F-03（`expected_version` 与结构字段校验）、F-04（`KeyEnter` 刷新当前指南）。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-002` · `roadmap_id: ACS-17B` · `plan_revision: 1` · `commit: 32190fc3cebe4d34c3bea3cbb5e203bbca24c5d5` · `outcome: pass` · 独立复审确认 F-01～F-04 全部关闭；`tests/studio_guides.py --case all` 7/7 PASS（`15.09s`，0 overruns）、`studio_window.py --case boot` 1/1 PASS（`5.85s`）、6 项对抗 ACE 重放 6/6 PASS（0 VM traps）。详录见 [plan-002.md](../../reviews/plan-002.md)。
- 2026-12-26 · `stage: merge` · `plan_id: PLAN-002` · `roadmap_id: ACS-17B` · `plan_revision: 1` · `outcome: archived` · 落地报告 [plan-002.md](../../reports/plan-002.md) 与规范 [guides.md](../../specs/acs-studio/guides.md)，归档至 `docs/plans/archive/002-acs-studio-guides.md`，解除 `PLAN-003` 前置依赖。

## 10. 待澄清事项

各提供方在 T-01 列出允许公开的入口和已验证制品，未发布的动态库 ABI 或 APE 扩展只展示边界。T-02 由产品仓记录每个已验证样例的精确复现指令。
