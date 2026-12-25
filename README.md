# ACS Studio

**ACS Studio** 是面向 AutoOS 用户和应用作者的独立 AutoUI 系统应用。用户可以按动作查找系统能力，应用作者可以比较接入方式、预览 Brick，并用样本把多个操作连成流程。

[应用设计](docs/design/01-acs-studio.md) · [AutoOS 产品设计](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md) · [ACS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center) · [跨仓计划登记表](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md)

## v0.6 范围

例如，给阅读器添加查词功能时，先在图鉴中查找“快查”，比较调用 Service 与嵌入查词面板的差异，再把查词结果的文本字段接到笔记。用样本模拟未命中、拒绝访问和保存成功，确认流程在哪一步停止。

| 路线 | 应用负责的交付 |
|---|---|
| [ACS-17A](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/ACS-17A-app.md) | 独立窗口、离线能力图鉴、搜索与按能力定位 |
| [ACS-17B](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/ACS-17B-guides.md) | Service、静态链接、动态链接、APE 插件、UI Brick 的接入指南 |
| [ACS-18A](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/ACS-18A-bricks.md) | 真实组件的样本预览、变体切换和键盘可完成的布局编辑 |
| [ACS-18B](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/ACS-18B-flows.md) | 事件与字段连线、模拟试跑、组合草稿导入和导出 |

## 当前进度

本仓已建立，默认分支为 `main`。当前提供设计和立项资料，尚无可运行的 AutoUI 工程。可将 [AutoOS 中的交互原型](https://github.com/auto-stack/auto-os/blob/main/docs/design/prototypes/acs.html) 保存为 HTML，在浏览器中离线走查。原型使用静态样本，不读取本机状态。

四项应用计划由 Spark 在本仓统一取号，按表中顺序推进。登记前的草案及依赖由 AutoOS [交接清单](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md) 维护。正式登记后，实施与复审记录归本仓各计划，AutoOS 负责系统装配和[联合验收](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md)。
