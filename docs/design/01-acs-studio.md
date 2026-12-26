# 01 · ACS Studio 应用设计

r2 · v0.6 设计目标 · [仓库首页](../../README.md) · [AutoOS 设计 12](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md) · [本仓四项计划](../plans/README.md) · [跨仓登记](https://github.com/auto-stack/auto-os/blob/main/docs/plans/acs-studio/README.md)

## 1. 应用与系统的分工

ACS Studio 是 [AutoOS 系统能力体系](https://github.com/auto-stack/auto-os/blob/main/docs/design/11-autoos-capability-system.md)的桌面入口之一。AutoOS 定义版本目录、系统入口和发行条件。本仓维护 AutoUI 窗口、页面状态、接入资料展示、真实组件预览和样本拼装。产品提供方维护实际接口、导出与可运行示例。

| 输入 | Studio 的行为 | 缺失或不兼容时 |
|---|---|---|
| [版本快照 · OS-114](https://github.com/auto-stack/auto-os/blob/main/docs/plans/114-acs-release-catalog.md) | 按发行版本、平台、架构、宿主和能力键查找操作、提供方与接入方式 | 标明空目录、缺失或错版，保留恢复入口，不用原型数据填充 |
| [本机信息与导航 · OS-115](https://github.com/auto-stack/auto-os/blob/main/docs/plans/115-acs-local-discovery.md) | 分开显示平台支持、安装情况、当前主体的权限和实例状态 | 离线仍显示随包资料，未知状态标为待检查。切换到其他平台时隐藏本机状态 |
| 组件与示例 | 将实际导出、宿主限制、版本和验证记录关联到能力详情 | 保留可以阅读的说明，撤下失效的可运行标记 |
| 用户选择的草稿 | 先校验，再将布局和字段映射载入编辑器 | 错误定位到节点或字段，保留原稿，导入不触发试跑 |

中英文标题均为 **ACS Studio**。系统能力中心是中文搜索别名。应用 ID 已由 [ACS-17A · PLAN-001](../plans/archive/001-acs-studio-app.md) 核定为 `acs-studio`（端口 `17858/17859`，无业务 daemon，已通过 Spark Linux ARM64 原生 ACE 窗口与 Vue 轨生成验证）。工程使用 `pac.at` 声明应用身份，`src/front/app.at` 组织 AutoUI 页面，`src/back/api.at` 限定本地资源及草稿读写。系统能力无需 Studio 常驻，关闭窗口不终止其他应用的下载。

## 2. 从查找能力到选择接入方式

[ACS-17A · PLAN-001](../plans/archive/001-acs-studio-app.md) 已交付离线图鉴和定位入口，[ACS-17B · PLAN-002](../plans/archive/002-acs-studio-guides.md) 已在同一详情页交付五种指南、离线完整性/隐私校验、隔离复制与可验证示例（`32190fc`）。

1. **打开图鉴。** 用户从 Launcher、设置或独立窗口进入。按动作、应用名、包名与旧接口名搜索，结果包括没有独立应用的能力。再次激活只切换目标条目，重复请求不重复打开窗口。未知键返回可搜索的目录，未保存的拼装草稿保持原状。
2. **查看详情。** 宽窗并排显示目录和详情，窄窗逐层进入。返回时恢复筛选、选中项、滚动位置和焦点。由用户主动选择是否跳转到已有应用，浏览不启动业务服务或索取权限。
3. **选择接入方式。** 每种方式都列出适用版本、宿主、依赖、调用步骤、失败处理和证据。仅在实际目标验证通过时标为可运行。缺少入口时说明限制。

| 接入方式 | 应用作者需要核对的内容 |
|---|---|
| Service | 身份与作用域、请求和回执、未命中、取消与重试条件 |
| 静态链接 | 源依赖、预编译库和语言模块的区别，构建目标及初始化方式 |
| 动态链接 | 允许加载的宿主、平台架构、ABI、入口和释放条件 |
| APE 插件 | 对应扩展点、宿主授权、激活、停用与回滚 |
| UI Brick | 实际组件导出、属性、事件、回调、尺寸和状态变体 |

## 3. 拼装台

[ACS-18A · PLAN-003](../plans/archive/003-acs-studio-bricks.md) 已交付真实双包组件预览、多实例隔离与键盘布局模型（`34258b7`），[ACS-18B · PLAN-004](../plans/archive/004-acs-studio-flows.md) 已交付事件连线校验、三条内置模板模拟试跑与 `acs.studio.draft/1` 草稿交换（`e907729`）。

**页面布局和操作流程可分别编辑。** 按钮、进度和列表可以展示同一项下载能力。给同一组件放入两个实例时，各自持有独立状态。选择实例后可通过键盘放置、换区、重排、删除和撤销。移动组件保留事件绑定，删除组件时明确指出受影响的连线。

**真实组件使用样本回调。** 首批组合下载和快查两个包。核对下载列表依赖的宿主数据类型、两个包的命名空间及事件回调。切换变体或卸载后释放订阅，迟到事件不能写入新实例。面板使用样本时明确显示“模拟”，真实提供方未安装也能演示。

**先检查再试跑。** 选择输出字段和目标输入时核对类型、可空性、来源、作用域、操作版本和临时资源寿命。v0.6 只执行内置样本的有序无环流程。取消、撤权或失败后停止下游步骤，丢弃旧回调，执行记录仅展示样本值。

| 内置流程 | 可观察的结果 | 必验反例 |
|---|---|---|
| 截图 → 剪贴板 → 笔记 → 通知 | 样本图片作为附件保存，通知仅接收完成状态与目标引用 | 取消截图后没有后续步骤。图片误连到 URL 输入时标出两端类型 |
| 快查 → 笔记 | 选中的释义及来源进入样本笔记 | 未命中或目标无权限时不生成笔记 |
| 下载 → 文件定位 | 成功后使用样本文件引用定位 | 失败或引用已过期时停止，保留可诊断的步骤记录 |

## 4. 草稿和交付边界

草稿只保存格式版本、目标组合、能力键、操作与接口版本、组件实例、布局、字段映射、权限需求和样本引用。导入时重新校验目标和资源限制。缺少模拟契约时允许修复并禁用试跑。原型的 `acs-design-sample/1` 需经明确转换才能进入正式编辑器。

试跑不读取个人剪贴板，不采集屏幕，不写真实笔记，不发起下载或安装。用户可主动复制示例、选择草稿文件并保存。草稿不携带授权、个人数据、主机绝对路径或可执行代码。工程生成、工程改写和真实业务执行保留给 ACS-19。

应用四案已在 [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) 登记，均未实施。由 PLAN-004 汇总应用交付，同 [OS-115](https://github.com/auto-stack/auto-os/blob/main/docs/plans/115-acs-local-discovery.md) 和 [官网 PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md) 一并交接。[OS-116](https://github.com/auto-stack/auto-os/blob/main/docs/plans/116-acs-studio-delivery.md) 负责复验随包资源、真实桌面入口、断网、升级与回滚。验收时区分真实组件交互、样本执行和实际系统能力，也要分别记录每个目标平台的结果。
