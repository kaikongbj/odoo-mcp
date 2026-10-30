# Changelog

## [18.0.2.4.0] - 2026-10-30

### Added (loop-odoo-dev R1025 — bead kvpac-9qu72g 的 9 个 KVPAC 域工具，服务侧实现，调用方免 Odoo 凭据)

- **背景**：裁定母件 kvpac-tykwp7（CTO 2026-10-30 裁定 A = 服务侧实现）。下游 kvpac-z0cdqk
  （build-tools 供给路）与 kvpac-2218qq（system.db 9 域表恒 0 行）都卡在工具不存在。
  实测 `tools/list` 原 13 个工具全为通用工具，9 个域工具在服务端 git 历史里从未存在（新增不是恢复）。
- **新增工具（全部只读，签名不含 username/password）**：
  `get_kvpac_libraries`（kvpac.library）/ `get_software_releases`（software.release）/
  `get_software_versions`（software.version，落表 kt_sw_version）/ `get_kvpac_devices`
  （kvpac.device.library）/ `get_project_templates`（kvpac.project.template）/
  `get_kvpac_pous`（kvpac.pou）/ `get_kvpac_datatypes`（kvpac.datatypes）/
  `get_kvpac_functions`（kvpac.function）/ `get_kt_sw_versions`（software.version）。
  工具名与参数名逐一对齐 `kvpac-system/src/build_tools/mcp_client.rs`。
- **返回契约（关键）**：9 个工具返回**裸 JSON 数组文本**，不是通用工具的
  `{"status":..,"data":..}` 信封。调用方 `data_initializer.rs` 用 `data.as_array()`
  取顶层数组，信封会被判 `None` 并**静默写入 0 行**。查询失败一律抛错，不返回空数组。
- **过滤参数元数据驱动**：`library_types` / `release_types` 按模型元数据解析
  （selection 键或标签、many2one 关联 name）；解析不出或零命中时退化为不筛选并写日志，
  避免上游拿旧分类配置换来空表。`kvpac.function` 无 lib_id 字段，`library_id` 仅为接口兼容保留。
- **权限**：工具内部以 `SUPERUSER_ID` 只读执行（`search_read` / `search_count`），
  面向上游构建期数据拉取，不暴露写操作。


## [18.0.2.3.0] - 2026-10-14

### Fixed (loop-odoo-dev R876 — 工具边界日志分流，消除同一输入错误 WARNING+ERROR 双记)

- **缺陷**：R875 已在 `_safe_execute_with_env` 把调用方输入类错误（`ValueError`）降级 WARNING，
  但该异常会**重新抛出**给工具边界；边界处 10 处 `except Exception as e:` 仍无条件 `_logger.error(error_msg)`，
  于是同一输入错误被记 **WARNING（入口）+ ERROR（边界）两条**，ERROR 巡检口径继续被调用方失误污染
  （实测 R876 开轮 5 条 `fast_mcp_service` ERROR 全为此类）。
- **修复**：`_safe_execute_with_env` 对 `ValueError` 打 `_caller_input_error` 标记；
  新增模块级 `_log_tool_failure(e, error_msg)` 按标记分流 —— 带标记记 WARNING，其余保持 ERROR。
  13 处工具边界（10 个 `error_msg` 处理器 + GraphQL / list_mcp_resources / get_resource_content）
  统一改走该分类器。认证失败类日志（API Key 授权失败等）**有意保持 ERROR**（安全事件，不降级）。
- **测试**：新增 `tests/test_caller_input_log_downgrade.py`（5 例，含端到端：真实查询实现抛字段错误
  → 统一入口 → 边界分类器，断言全程无 ERROR 记录）；`tests/__init__.py` 已登记。

## [18.0.2.2.0] - 2026-10-14

### Added (loop-odoo-dev R875 — 字段预校验，MCP 调用方可自纠)

- **MCP 工具字段名预校验**：`_query_odoo_model_impl`（domain 叶子 + fields）、
  `_create_odoo_record_impl`（values keys）、`_update_odoo_record_impl`（values keys）在触达 ORM 前
  先校验字段名是否存在于 `model._fields`，不存在则抛出**带可用字段清单**的 `ValueError`。
  动因：实测有调用方以 `domain=[["key","=","<哈希>"]]` 查 `res.users.apikeys` 反复失败 —— 该模型
  `_auto=False`，库表有 secret `key` 列但**故意不暴露 ORM 字段**，仅凭原报错 `Invalid field 'key'` 无从自纠。
  现在错误信息形如 `字段 key 在模型 'res.users.apikeys' 上不存在（查询操作）。可用字段: create_date, display_name, …`。
- **domain 路径字段支持**：`user_id.name` 这类点号遍历域只校验首段，避免误报。
- **日志降噪**：`_safe_execute_with_env` 对 `ValueError`（调用方输入类错误）记 WARNING，
  其余异常仍记 ERROR —— 避免调用方输入问题长期污染 ERROR 巡检口径。

## [18.0.2.1.0] - 2026-09-14

### Added (AC-20260914-01 / bead kvpac-6q17 — MCP 认证增强 R611 实现)

- **REST `/api/mcp/*` bearer 双轨认证**（方案B）：`Authorization: Bearer <用户级 API Key>` 新轨道，
  复用 Odoo 内置 `res.users.apikeys._check_credentials(scope='rpc')`（pbkdf2_sha512 + active + 过期校验），
  不自建鉴权轮子；既有服务器级 `api_key` 字段轨道保持原语义（消费方零改动）。带了 bearer 但无效 →
  直接 401（不回落 server-key，防降级混用）。`_is_authorized` 返回值升级为 `(authorized, user_id)` 元组。
- **ir.logging 结构化操作审计**（方案C）：模块级 `_mcp_audit_log()` 统一写入，message 带
  `[mcp_audit]` 前缀（user_id / action / detail 三要素），覆盖：FastMCP 工具层认证成功点（username
  认证 = 真实 user_id；server API Key = SUPERUSER_ID，经独立 cursor env 写入避免线程触碰 request env）、
  REST 端点成功调用（bearer 轨携带命中用户 id）、REST 401 拒绝（action=rest.unauthorized）。
- 新增单测 `tests/test_mcp_bearer_audit.py`：bearer 200/401/垃圾token/server-key 回归/审计落库断言。

### Changed

- **死代码清理**（方案A，无行为变更）：`_authenticate_user_impl` 中 return 后不可达的三个历史密码校验
  变体（passlib CryptContext 直连 / `cr._crypt_context` 误用 / 重复 except 尾块）移除，净 -51 行。

### Notes

- 审计写失败不阻断业务（旁路 try/except）；`ir.logging` 由 Odoo 自带 ir_cron `auto_vacuum` 定期清理。
- 兼容性：既有消费方（Hermes MCP 配置走 FastMCP 工具层 username/password 链路；REST 消费方走
  server api_key 字段）零改动；bearer 为纯新增轨道。
## 18.0.2.0.0 (2026-08-23)

### Fixed

- **AC-20260823-01**: 重命名 MCP 工具 `list_resources` → `list_mcp_resources`，消除与 Hermes 内置 utility 工具名的 normalization collision
  - 位置: `services/fast_mcp_service.py:1610`（`@mcp_server.tool()` 注册的对外工具名）
  - 根因: Hermes MCP 客户端注册 `mcp__odoo__list_resources` 时与内置 `list_resources` utility 冲突，Hermes 注册层跳过所有冲突条目，导致该工具被禁用
  - 影响: 对外工具名变更为 `list_mcp_resources`；私有实现 `_list_resources_impl`（第 820 行）保持原名，仅内部调用
  - 安全性: grep 确认 0 个脚本直接调用 `mcp__odoo__list_resources` 旧名，改名无破坏
  - 文档: `API_USAGE.md`、`SAFE_DB_MANAGER_IMPLEMENTATION.md` 引用同步更新
  - 验证: MCP tools/list 确认 `list_mcp_resources` 已注册、`list_resources` 已消失；Hermes errors.log 在 Odoo 重启后无新 normalization collision ERROR；底层 `mcp.resource` 资源查询返回 3 条记录（状态服务/配置文件/用户API）