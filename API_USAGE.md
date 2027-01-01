# Odoo MCP API 使用说明

本文档描述 ChatGPT 等 MCP Client 访问 Odoo 18 MCP Server 的受控接口。Odoo 仅提供 MCP 工具，不直接连接或调用大模型。

## 连接与认证

- 传输：Streamable HTTP。
- MCP Endpoint：由部署配置提供，例如 `http://<odoo-host>:10889/mcp`。
- 认证：仅接受 HTTP `Authorization: Bearer <server-api-key>`。
- 不接受工具参数中的 `username` / `password`。
- 不接受 `serverAuthToken`、查询字符串或其他自定义认证 Header。
- MCP Server 配置中的 API Key 必须绑定 `api_user_id)，且该用户必须启用、为内部用户、具有普通内部用户组权限，并且不能属于系统管理员组。
- 未配置用户、Token 不匹配、用户停用或用户权限不合格时，一律拒绝访问；禁止回退到 `SUPERUSER_ID`。

在 Odoo MCP Server 配置表单中，管理员需要分别配置 API Key 和 MCP 只读用户。不要把模型供应商 API Key 或其他模型凭据配置到 Odoo。

## 当前开放的只读工具

| 工具 | 用途 |
|---|---|
| `query_odoo_model` | 按允许的模型、字段和查询条件读取记录 |
| `get_odoo_record` | 读取单条记录的允许字段 |
| `get_odoo_model_metadata` | 读取允许模型及字段的有限元数据 |
| `get_hmi_widgets` | 查询 KVPAC HMI 控件目录 |
| `get_hmi_styles` | 查询 KVPAC HMI 样式目录 |
| `get_users` | 查询 KVPAC 用户目录，仅返回 ID 和名称 |

创建、修改、删除、任意模型方法执行、发送消息和 GraphQL 均不开放。MCP Resources 协议注册已关闭。兼容性 HTTP 资源读取路由仍保留，但必须使用同一 Bearer Token，且仅能读取该 Token 绑定服务器下、当前 Odoo 用户有权访问的资源。

## 业务模型白名单

首阶段允许以下模型：

- `res.partner`
- `product.product`
- `sale.order`
- `purchase.order`
- `mrp.production`
- `mrp.bom`
- `stock.picking`
- `stock.quant`
- `account.move`
- `crm.lead`
- `project.task`
- `hr.employee`
- `repair.order`

另有三个仅用于 KVPAC 目录查询的模型：`kvpac.hmi.widgets`、`kvpac.hmi.style`、`kvpac.user`。

每个模型均有独立字段白名单。请求字段、domain 条件字段和排序字段都必须在该模型的白名单中。不存在或未开放的模型、字段和排序项会被拒绝。默认每次最多返回 200 条记录。

## 兼容性 HTTP 只读路由

- `GET /api/mcp/servers`：仅返回当前 Bearer Token 绑定的服务器。
- `GET /api/mcp/resources`：读取该服务器下当前用户有权访问的资源。
- `GET /api/mcp/resource/<resource_id>`：读取该服务器下单条授权资源，不更新访问时间。
- `GET /api/mcp/server/<server_id>/health`：读取健康状态摘要。
- `GET|POST /api/mcp/server/<server_id>/fastmcp`：仅返回服务器状态元数据，不代理任意请求体。

上述路由只接受 `Authorization: Bearer`。旧 GraphQL 路由以及 HTTP 启停服务器路由已移除。服务器启停仅允许通过 Odoo 管理界面完成。

## 权限执行

所有查询均使用绑定的 Odoo 内部用户 UID 创建独立 Environment，不使用 `.sudo()` 执行业务查询，并由 Odoo ACL 与 Record Rules 进一步限制可见数据。MCP 字段白名单是额外的收敛层，不替代 Odoo 原生权限。

## 查询示例

```json
{
  "tool": "query_odoo_model",
  "arguments": {
    "model_name": "res.partner",
    "domain": "[[\"is_company\", \"=\", true]]",
    "fields": "[\"id\", \"name\", \"email\"]",
    "limit": 20,
    "offset": 0,
    "order": "name ASC"
  }
}
```

## 安全边界

- MCP 工具列表只注册上表中的只读工具。
- 所有工具调用都必须先通过 Bearer Token 认证。
- 不接受用户名密码作为工具参数。
- 不将认证失败降级为管理员身份。
- 不提供写操作、任意模型方法、GraphQL 或数据库直连能力。
- 不在日志或工单中记录完整 API Key。
- 生产部署前必须备份 Odoo 数据库及模块文件，并由本地 Gitea 构建/测试流程验证；GitHub PR 合并不代表生产部署完成。
