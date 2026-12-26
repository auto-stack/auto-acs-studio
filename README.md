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

## 应用身份（PLAN-001 核定）

- **注册 ID**：`acs-studio`（已核对 `auto-os/apps.manifest` 无冲突）
- **端口**：`front_port: 17858`、`back_port: 17859`（已核对 `auto-os/apps.manifest` 无冲突）
- **后台依赖**：无业务 daemon（独立只读读取随包 `resources/catalog/`）
- **入口**：`pac.at`、`src/front/app.at`、`src/back/api.at`
- **验证入口**：`python3 tests/studio_window.py --case all`

## 当前进度

`PLAN-001`（ACS-17A 独立 AutoUI 应用与离线图鉴）正在本仓 `main` 推进；系统注册、组合固定与联合验收由 [AutoOS PLAN-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md) 负责。ACS-19 仍为后续候选。
