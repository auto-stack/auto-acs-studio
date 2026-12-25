# ACS Studio 仓库约定

ACS Studio 是 AutoOS 的独立 AutoUI 系统应用。以[应用设计](docs/design/01-acs-studio.md)和 [AutoOS 路线](https://github.com/auto-stack/auto-os/blob/main/docs/roadmaps/autoos-capability-system.md#acs-center)界定范围。图鉴读取版本快照，预览和试跑只用样本。桌面注册、组合固定和系统联验归 AutoOS。

## 检出与协作

遵守 [AutoOS 仓规](https://github.com/auto-stack/auto-os/blob/main/AGENTS.md)和[应用工作流程](https://github.com/auto-stack/auto-os/blob/main/docs/design/strategy/app-submodule-workflow.md)。在独立 clone 的 `main` 上单写者顺序工作、复审。Spark 使用 `~/autostack/auto-acs-studio`，Windows 使用 `D:/autostack/auto-acs-studio`。先核对根目录、origin、分支、HEAD 和在途修改，只快进同步，只提交本任务文件。禁止强推、切走或清理他人修改。

禁止在组合子模块里开发，禁止 junction、symlink 和共享 Git 目录。跨仓依赖按环境变量、同级独立检出、平台主检出解析。交付先推产品仓并回读真实提交，系统装配由 AutoOS 对应计划另行执行。

## auto-plan 流程

1. **auto-plan-new** 在 Spark 的独立主检出运行 `bash scripts/new-plan.sh <slug>`。核对活动及归档计划，填完[执行合同](docs/plans/README.md)后连同本仓 `docs/plans/.next-id` 一起提交。其他机器同步已分配的文件和提交。禁止手工预占、跨仓借号、回收旧号或绕过检查。
2. **auto-plan-work** 仅在获准实施且直接前置已交付后将 `drafting` 改为 `executing`。核对实际依赖与版本，按 §8 完成并验证任务，在 §9 记录结果和缺口。任务完成才增加 `current_step`。交付执行项齐备后进入 `execution_done`。
3. **auto-plan-review** 冻结提交，由独立复审者核对每项 AC、代码、正反例、下游采用和规范增量。核查遗漏、延期、替代实现、警告和格式。退修回 `executing`，保留首败和复验记录。通过后填写规范影响字段、复审结论并置 `reviewed`。
4. **auto-plan-merge** 按[规范约定](docs/specs/README.md)核实落地行为，补齐来源与反链，更新设计、路线和交接记录。验证实际主线和受影响消费者后以 `git mv` 移到 `docs/plans/archive/`，置 `archived` 终态。新工作另立计划。

## 验证与记录

文档和取号工具只做定向检查。应用实施按同源场景核验适用的 Vue、VM、AV、A2R 及独立窗口、RQ 宿主，记录实际平台、工具链、输入、业务断言与失败恢复。已退役或不支持的路径列依据，未验项不计通过。原型走查、仅编译或首帧不能代替真实交互。产品仓工作不触发语言仓的 Cargo 回归。

可复验的摘要写入计划，外部测试输出和本机数据不入库。只在已授权范围内提交推送。
