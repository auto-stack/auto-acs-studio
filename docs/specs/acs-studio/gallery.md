# ACS Studio 独立应用与离线图鉴规范

状态：已交付（[PLAN-001](../../plans/001-acs-studio-app.md) · ACS-17A）
主办仓：`auto-acs-studio` · 设计依据：[01 · ACS Studio 应用设计 §1～2](../../design/01-acs-studio.md)、[AutoOS 设计 12](https://github.com/auto-stack/auto-os/blob/main/docs/design/12-acs-capability-center.md)

## 1. 应用身份与隔离边界

| 字段 | 冻结值 | 核对结论 |
|---|---|---|
| 产品展示名（中/英） | `ACS Studio` / `ACS Studio` | “系统能力中心”仅作中文检索别名 |
| 注册应用 ID | `acs-studio` | 与 `auto-os/apps.manifest` 现存 30 条活跃入口零冲突 |
| 端口分配 | `front_port: 17858`, `back_port: 17859` | 与 `apps.manifest` 全量端口零冲突 |
| 应用清单 | `pac.at` (`scene: "ui"`, `category: "system"`, `desktop: "true"`) | 显式不声明任何业务 `daemon` |
| 主题与样式 | `vendor/themes` (`themes 0.2.0`) + `vendor/stylekit` | 根 `App` 绑定 `design { theme: .theme_name; mode: ... }` |

## 2. 离线图鉴与受限资源读取

- `src/back/api.at` 仅提供只读受限端点 `#[api(method = "POST", path = "/api/acs/load-catalog")] pub fn acs_load_catalog(expected_version str) CatalogLoadResult`，读取随包 `resources/catalog/v<ver>/acs-catalog.public.json`（或测试显式 `ACS_STUDIO_CATALOG_PATH`）。
- 不联网、不探测宿主业务服务、不依赖 `docs/design/` 或交互原型 HTML。
- 目录缺失（`CATALOG_MISSING`）、空文件（`CATALOG_EMPTY`）、JSON/Schema 损坏（`CATALOG_CORRUPTED`/`CATALOG_SCHEMA_INVALID`）或版本不符（`CATALOG_VERSION_MISMATCH`）均返回显式可恢复错误状态且记录数为 0，严禁回退到硬编码原型样本。

## 3. 检索、布局与键盘导航

- `src/front/store.at`、`src/front/pages/gallery.at` 与 `src/front/pages/detail.at` 共用一份离线目录模型，支持按用户动作（如“复制粘贴”）、产品名、旧名（如 `todo`）、接口契约（如 `downloads.fpack/1`）及包名检索，覆盖无独立 App 的能力（`clipboard`、`screenshot`、`install`）。
- 切换目标平台（`linux/arm64` / `windows/amd64`）时重新评估该平台公开支持并隐藏本机状态，避免将本机状态投射到其他平台。
- 窄窗（单栏逐层进入 + 返回）与宽窗（双栏并排）共用同一状态；返回列表时保留筛选、选中项、焦点索引和滚动偏移。

## 4. 导航意图与只读本机状态

- `src/front/navigation.at` 与 `resources/navigation-samples.json` 固定与 `auto-os/PLAN-115` 交换的导航样本（首启、同窗激活、重复请求序号、未知键、旧客户端退回）。
- 导航意图仅定位条目与详情页签，绝不触发业务操作（`user_open_count` 仅在用户主动点击打开获准入口时递增）。
- 相同或更小 `req_seq` 的重复请求忽略不重复定位；未知键或非法格式键退回可搜索图鉴并提示，同时完整保留未保存草稿（`draft_dirty`/`draft_summary`）。
- 本机状态将平台支持、提供方安装、主体权限、实例健康分栏展示：独立运行或跨平台视图显示 `unknown`，过期证据显示 `待检查`。

## 5. 验证入口

- `python3 tests/studio_window.py --case {boot,gallery,navigation,all}`：在隔离无头 Weston Wayland 环境下执行真实 `auto-ui-tool --internal-vm-exec-ace src/front/app.at` 窗口并核验 `auto-ui-tool gen-vue` Vue 生成链路。
