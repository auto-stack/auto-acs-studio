# ACS Studio

**ACS Studio** 是面向 AutoOS 用户和应用作者的独立 AutoUI 系统应用。用户可以按动作查找系统能力，应用作者可以比较接入方式、预览 Brick，并用样本把多个操作连成流程。

[应用设计](docs/design/01-acs-studio.md) · [本仓计划](docs/plans/README.md) · [AutoOS 产品设计](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md) · [ACS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center) · [跨仓计划登记表](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md)

## v0.6 范围

例如，给阅读器添加查词功能时，先在图鉴中查找“快查”，比较调用 Service 与嵌入查词面板的差异，再把查词结果的文本字段接到笔记。用样本模拟未命中、拒绝访问和保存成功，确认流程在哪一步停止。

| 路线 | 应用负责的交付 |
|---|---|
| [ACS-17A · PLAN-001](docs/plans/001-acs-studio-app.md) | 独立窗口、离线能力图鉴、搜索与按能力定位 |
| [ACS-17B · PLAN-002](docs/plans/002-acs-studio-guides.md) | Service、静态链接、动态链接、APE 插件、UI Brick 的接入指南 |
| [ACS-18A · PLAN-003](docs/plans/003-acs-studio-bricks.md) | 真实组件的样本预览、变体切换和键盘可完成的布局编辑 |
| [ACS-18B · PLAN-004](docs/plans/004-acs-studio-flows.md) | 事件与字段连线、模拟试跑、组合草稿导入和导出 |

## 当前进度

本仓已建立，默认分支为 `main`。当前提供设计和立项资料，尚无可运行的 AutoUI 工程。可将 [AutoOS 中的交互原型](https://github.com/auto-stack/auto-os/blob/main/docs/design/prototypes/acs.html) 保存为 HTML，在浏览器中离线走查。原型使用静态样本，不读取本机状态。

四项应用计划已在 Spark [正式登记](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965)，共 12 项任务，均为 `drafting`，尚未执行。收到 [AutoOS PLAN-114](https://github.com/auto-stack/auto-os/blob/main/docs/plans/114-acs-release-catalog.md) 的发行快照和测试样本后按上表顺序推进。实施与复审记录归[本仓计划](docs/plans/README.md)。AutoOS [PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md) 汇合本机、官网和应用三路交付，负责预装和联合验收。ACS-19 仍为后续候选。
