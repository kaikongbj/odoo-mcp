# Changelog

## 18.0.2.0.0 (2026-08-23)

### Fixed

- **AC-20260823-01**: 重命名 MCP 工具 `list_resources` → `list_mcp_resources`，消除与 Hermes 内置 utility 工具名的 normalization collision
  - 位置: `services/fast_mcp_service.py:1610`（`@mcp_server.tool()` 注册的对外工具名）
  - 根因: Hermes MCP 客户端注册 `mcp__odoo__list_resources` 时与内置 `list_resources` utility 冲突，Hermes 注册层跳过所有冲突条目，导致该工具被禁用
  - 影响: 对外工具名变更为 `list_mcp_resources`；私有实现 `_list_resources_impl`（第 820 行）保持原名，仅内部调用
  - 安全性: grep 确认 0 个脚本直接调用 `mcp__odoo__list_resources` 旧名，改名无破坏
  - 文档: `API_USAGE.md`、`SAFE_DB_MANAGER_IMPLEMENTATION.md` 引用同步更新
  - 验证: MCP tools/list 确认 `list_mcp_resources` 已注册、`list_resources` 已消失；Hermes errors.log 在 Odoo 重启后无新 normalization collision ERROR；底层 `mcp.resource` 资源查询返回 3 条记录（状态服务/配置文件/用户API）