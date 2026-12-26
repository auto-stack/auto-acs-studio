---
roadmap_id: ACS-17A
plan_id: PLAN-001
status: archived
feature_name: acs-studio-app
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-os/PLAN-114"]
supersedes_spec_components: []
new_spec_components: ["docs/specs/acs-studio/gallery.md"]
touched_goals: ["ACS-17A"]
affects: [auto-acs-studio/gallery]
current_step: 3
total_steps: 3
---

# [PLAN-001] ACS-17A · 独立 AutoUI 应用与离线图鉴

## 0. 变更摘要

v0.6 实施计划 r1 · auto-acs-studio 主办。[本仓计划](README.md) · [跨仓登记与交接](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) · [交付范围](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-17)

## 1. 目标

随版本提供可独立启动的 ACS Studio，用户断网也能浏览全部发行能力、切换平台、按动作或旧名搜索、查看详情并返回原位置。

## 2. 架构方案

AutoUI 的列表、详情与导航状态共用一份目录模型。独立启动读取随包资源。受管窗口再叠加当前宿主提供的状态。导航意图只选中条目，不能执行该条目的业务。

## 3. 技术栈

独立产品仓的 Auto 工程、AutoUI、`pac.at`、`src/front`、`src/back`，本地样本和真实窗口测试。复用现有主题与控件，不以 WebView 包装 HTML。

## 4. 需求分析与背景调查

AutoOS `4862b01` 的 `apps.manifest` 尚无 Studio。[设计 12 §1](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md) 确定独立应用身份。同级 `../auto-explorer/pac.at` 的 `scene`、`category`、`desktop` 和双语标题可借鉴，不能照搬 `daemon: "auto-get"`。`../auto-explorer/tests/ace_acceptance.py` 可参考会话与状态断言，需另验真实窗口。[交互原型](https://github.com/auto-stack/auto-os/blob/main/docs/design/prototypes/acs.html) 只供走查。

依据[应用设计 §1～2](../design/01-acs-studio.md)、[体系设计 11 §9](https://github.com/auto-stack/auto-os/blob/main/docs/design/11-autoos-capability-system.md#capability-directory) 与 [AutoOS 设计 12](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md)。按 [AutoOS 6035a25 · ACS-17A §0～10](https://github.com/auto-stack/auto-os/blob/6035a25fef459c9ae641c23b40801c7f4813ab10/docs/plans/acs-studio/ACS-17A-app.md) 登记。产品仓 `ada26d8` 只有 README 与应用设计，尚无可运行工程或[已交付规范](../specs/README.md)。本轮仅授权立项、登记与提交推送。

**直接前置**为 [ACS-16A · auto-os/PLAN-114](https://github.com/auto-stack/auto-os/blob/main/docs/plans/114-acs-release-catalog.md)。接收双版本、双平台快照、异常目录及独立预期清单。**下游**为 [ACS-17B · PLAN-002](002-acs-studio-guides.md)。交付可启动应用、稳定能力键、选中项和详情页入口。

实施与复审按[仓规](../../AGENTS.md)在 Spark Linux ARM64 的 `~/autostack/auto-acs-studio` 独立主检出 `main` 顺序进行。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块中开发。M4～M8 的 AACE 仅在 Spark 验证，按 [M8.5 分站安排](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 和 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance) 交接。系统注册、预装与真实桌面联验归 [AutoOS PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md)。

## 5. 详细设计

1. 产品名为 ACS Studio，仓名为 `auto-acs-studio`，建议注册 ID 为 `acs-studio`。核验 ID 和未占用的 17xxx 端口，在 `pac.at` 设 `scene: "ui"`、`category: "system"`、`desktop: "true"` 与一致的 `title`、`title_zh`。新应用不声明 AutoGet 等业务 daemon。
2. 首页显示版本、平台与目录来源。按用户动作、产品、接口、旧名和包名检索，涵盖无独立 App 的项目。切换平台时不将本机状态投射到另一平台。窄窗保留返回路径，宽窗并排，主题、键盘焦点和筛选随导航恢复。
3. 与 ACS-16B 共定目标键和视图的样本。无宿主时只呈现公开支持和本机未知，失效键回到搜索。目录损坏、空、缺失和版本不符各给出可恢复说明，不能回退到内置的十二个设计样本。
4. 中英文标题均为 ACS Studio，“系统能力中心”为搜索别名。与 [ACS-16B · auto-os/PLAN-115](https://github.com/auto-stack/auto-os/blob/main/docs/plans/115-acs-local-discovery.md) 并行交换首启、同窗激活、旧客户端及重复序号样本，无相互前置。区分平台支持、提供方安装、当前主体权限和实例健康。切换目标隐藏本机状态，过期显示待检查。返回恢复选中项、滚动与焦点，导航及未知键均保留未保存草稿。使用入口只在用户主动选择后跳到已有获准目标。指南与拼装入口随下游交付启用。

### 规范增量

- SD-01 · 本仓尚无可启动应用或目录读取契约。拟在产品仓新增 `docs/specs/acs-studio/gallery.md`。记录独立 AutoUI 应用身份、离线图鉴、导航、只读状态和失败降级契约。桌面注册归 ACS-RC。对应 AC-01～03。

**文档回填。** 交付时按实测结果更新[应用设计](../design/01-acs-studio.md)和[ACS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center)的交付证据。执行进度只在本计划维护。

## 6. 测试设计

以下命令均从本仓根目录执行，测试脚本与夹具由 §8 新增。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · 在产品仓执行 `python3 tests/studio_window.py --case boot`。从清洁检出制包并断网启动真实窗口，记录加载的包和入口，核对标题、图标、主题、重启和零业务进程唤醒。安装环境不带原型或设计目录，图鉴仍须正常显示。
- V-02 · `python3 tests/studio_window.py --case gallery`。分别使用两种长度的目录，逐一与快照键对照。搜索“复制粘贴”、`todo` 和旧接口，切换平台、缩窄、键盘返回，确认选中项、焦点与状态恢复。
- V-03 · `python3 tests/studio_window.py --case navigation`。无宿主与模拟受管激活各试一次，覆盖旧键、目标不在本版、首次与重复请求，损坏目录不能显示伪造成功。真实桌面回路归 RC。

**补充断言。** T-01 先验证最小启动，T-02 接入目录后完整重放 V-01。V-02 比对每个目标下的目录键、筛选结果和滚动位置。V-03 用相同请求序号重复激活，核对只定位一次且未保存状态不变（先用合成草稿，PLAN-004 交付后由 RC 用真实编辑状态重放）。分测空、缺失、错版、损坏和过期。记录业务进程、授权提示及业务提交增量为零。

同一输入分别核对适用的 Vue、VM 和目标宿主实际采用的 AV、A2R、独立窗口或 RQ 路径。记录工具链、包和宿主版本。已退役、不支持或未实测的组合列明依据和缺口，原型或首帧不能代替交互验证。

## 7. 验收标准

work 逐项提交验证结果，review 独立复核，merge 按冻结提交确认下游采用与规范落地。

- AC-01 · 应用窗口独立启动不依赖浏览器或服务进程，干净环境可重建。（V-01）
- AC-02 · 目录无漏项，筛选、旧名、窄窗和键盘路径可复现。（V-02）
- AC-03 · 合法导航打开对应条目且不提交业务。错误与离线未知有明确状态。（V-03）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 核对产品仓独立检出的 main 和计划登记结果，补 README 反链、`pac.at`、`src/front/app.at` 和测试入口。检查名、ID、端口、依赖及最小打包启动。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 新增 `src/front/store.at`、`src/front/pages/gallery.at`、`src/front/pages/detail.at` 与受限的 `src/back/api.at` 资源读取，接入目录、搜索、筛选、布局和焦点。V-02 / AC-02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/navigation.at` 与 `tests/studio_window.py` 的异常目录和激活回放，交接可启动制品、稳定链接样本及目录版本。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · [原始范围与验收基线](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-17A-app.md)，2026-12-26 按 §4 交接稿转入本仓，保留三项任务与正反例。
- 2026-12-26 · `stage: new` · `plan_id: PLAN-001` · `roadmap_id: ACS-17A` · `plan_revision: 1` · `outcome: pass` · `next: 待 auto-os/PLAN-114 交付并获实施授权后进入 work T-01`。仅完成正式立项，未执行、未复审、未发行。
- 2026-12-26 · `stage: work` · `plan_id: PLAN-001` · `roadmap_id: ACS-17A` · `plan_revision: 1` · `outcome: execution_done` · `repo: /home/zpm/autostack/auto-acs-studio` (`main`) · 完成 T-01～T-03 及 SD-01（`docs/specs/acs-studio/gallery.md`）。核定应用 ID `acs-studio`、端口 `17858/17859`、无业务 daemon，交付 `pac.at`、`src/back/api.at`、`src/front/{app,store,navigation,pages/gallery,pages/detail}.at`、`resources/catalog/{v0.5.0,v0.6.0-rc1}/`、`resources/navigation-samples.json` 与 `tests/studio_window.py`。实测路径（Spark Linux ARM64, `auto-ui-tool --internal-vm-exec-ace` 隔离无头 Weston Wayland + `auto-ui-tool gen-vue` Vue 轨生成）：`python3 tests/studio_window.py --case all` 7/7 PASS (31.197s，单用例 2.20s～7.20s <= 10.000s，0 超时，0 业务进程启动；A2R 安装态与 RQ 宿主实机联验按 §4 归 AutoOS PLAN-116)。`next: review`。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-001` · `roadmap_id: ACS-17A` · `plan_revision: 1` · `reviewed_commit: 33fcd21a541eedd2bac393892245ed50722048bb` · `outcome: needs_fix` · 独立复审发现 F-01（`req_seq > 10` 去重失效）、F-02（`..` 遍历未拒与畸形目录触发 VM trap）、F-03（未索引 `contract_version`、缺 `files`/`language` 分类、切回本机平台丢失本机状态）、F-04（死代码与旧式空键横幅）。`next: work`。
- 2026-12-26 · `stage: review` · `plan_id: PLAN-001` · `roadmap_id: ACS-17A` · `plan_revision: 1` · `reviewed_commit: 17619a1a260d26eda53fb6abd1856eb3610fc104` · `outcome: pass` · 独立复审复验 17/17 对抗用例及 10/10 套件全部通过（`34.9727s`，`overruns=0`，最大单用例 `5.7389s <= 10.000s`，`audit_autoui.py` 0 死样式），详见 [plan-001.md](../../reviews/plan-001.md)。`next: merge`。
- 2026-12-26 · `stage: merge` · `plan_id: PLAN-001` · `roadmap_id: ACS-17A` · `plan_revision: 1` · `landed_commit: 17619a1a260d26eda53fb6abd1856eb3610fc104` · `outcome: archived` · 已沉淀规范 [gallery.md](../../specs/acs-studio/gallery.md)、交付报告 [plan-001.md](../../reports/plan-001.md) 并归档，解锁下游 PLAN-002。

## 10. 待澄清事项

产品仓及主分支已确认。T-01 由应用负责人核对 ID 和端口，将结果写入 README 与交接表。禁止在 AutoOS 的 apps/ 内代建产品。
