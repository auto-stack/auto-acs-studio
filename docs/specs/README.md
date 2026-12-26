# 现行规范

`docs/specs/` 下的 AutoDown 文档是本仓已交付行为的唯一规范来源。设计目标见[应用设计](../design/01-acs-studio.md)，待交付合同和验证记录见[计划](../plans/README.md)。已交付规范：

- [ACS Studio 离线图鉴与独立应用契约](acs-studio/gallery.md)（[PLAN-001](../plans/archive/001-acs-studio-app.md) · ACS-17A）
- [ACS Studio 五种接入指南与可验证示例](acs-studio/guides.md)（[PLAN-002](../plans/archive/002-acs-studio-guides.md) · ACS-17B）
- [ACS Studio 真实 Brick 预览与页面拼装](acs-studio/bricks.md)（[PLAN-003](../plans/archive/003-acs-studio-bricks.md) · ACS-18A）
- [ACS Studio 事件连线、模拟试跑与草稿交换](acs-studio/flows.md)（[PLAN-004](../plans/archive/004-acs-studio-flows.md) · ACS-18B）

- 按职责维护 `docs/specs/acs-studio/<module>.md`。同一契约只维护一处，外仓契约引用其权威来源。分类、关系、历史由应用派生，不维护 JSON 台账或手写派生索引。
- review 用 §5 的 `SD-*` 对照实现、调用者和验收结果，核实 `supersedes_spec_components`、`new_spec_components`、`touched_goals`。没有对应项就留空，不虚构目标。
- merge 只沉淀已复审且落地的行为。注明来源计划与修订、适用平台、入口、兼容与失败边界，引用归档计划和实际交付提交。核对相对路径、反链与目标身份。单次测试数据、临时状态与待办留在计划中。
