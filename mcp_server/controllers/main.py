import importlib
import json
import logging
import secrets

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class MCPServerController(http.Controller):

    def _get_authorized_server(self, server_id=None):
        """Resolve exactly one active MCP server from an Authorization Bearer token."""
        authorization = request.httprequest.headers.get("Authorization", "")
        if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
            return None
        token = authorization[7:].strip()
        if not token:
            return None
        try:
            servers = request.env["mcp.server"].sudo()
            if server_id:
                candidates = servers.browse(int(server_id))
            else:
                candidates = servers.search([("active", "=", True)])
            for server in candidates:
                if not server.exists() or not server.active or not server.api_key:
                    continue
                if not secrets.compare_digest(str(server.api_key), token):
                    continue
                user = server.api_user_id
                if not user or not user.exists() or not user.active or user.share or user.id == 1:
                    continue
                if not user.with_user(user).has_group("base.group_user"):
                    continue
                if user.with_user(user).has_group("base.group_system"):
                    continue
                return server.with_user(user)
        except (TypeError, ValueError):
            return None
        except Exception as exc:
            _logger.warning("MCP HTTP authorization rejected: %s", exc)
            return None
        return None

    def _get_fastmcp_service(self):
        try:
            module = importlib.import_module("odoo.addons.mcp_server.services.fast_mcp_service")
            return module.FastMCPService.get_instance()
        except Exception as exc:
            _logger.error("Unable to load FastMCP service: %s", exc)
            return None

    @http.route("/api/mcp/servers", auth="public", type="json", methods=["GET"], csrf=False)
    def get_servers(self, **kwargs):
        server = self._get_authorized_server()
        if not server:
            return {"status": "error", "message": "Unauthorized", "code": 401}
        return {
            "status": "success",
            "data": [{
                "id": server.id,
                "name": server.name,
                "server_url": server.server_url,
                "port": server.port,
                "state": server.state,
                "last_connection": server.last_connection,
            }],
        }

    @http.route("/api/mcp/resources", auth="public", type="json", methods=["GET"], csrf=False)
    def get_resources(self, server_id=None, **kwargs):
        server = self._get_authorized_server(server_id=server_id)
        if not server:
            return {"status": "error", "message": "Unauthorized", "code": 401}
        try:
            resources = request.env["mcp.resource"].with_user(server.api_user_id).search([
                ("active", "=", True), ("server_id", "=", server.id)
            ])
            return {"status": "success", "data": [{
                "id": item.id,
                "name": item.name,
                "resource_uri": item.resource_uri,
                "server_id": item.server_id.id,
                "server_name": item.server_id.name,
                "resource_type": item.resource_type,
                "last_fetch": item.last_fetch,
            } for item in resources]}
        except Exception as exc:
            _logger.error("MCP resource list failed: %s", exc)
            return {"status": "error", "message": "Access denied or resource query failed"}

    @http.route("/api/mcp/resource/<int:resource_id>", auth="public", type="json", methods=["GET"], csrf=False)
    def get_resource_content(self, resource_id, **kwargs):
        server = self._get_authorized_server()
        if not server:
            return {"status": "error", "message": "Unauthorized", "code": 401}
        try:
            resource = request.env["mcp.resource"].with_user(server.api_user_id).search([
                ("id", "=", resource_id), ("server_id", "=", server.id), ("active", "=", True)
            ], limit=1)
            if not resource:
                return {"status": "error", "message": "Resource not found"}
            return {"status": "success", "data": {
                "id": resource.id,
                "name": resource.name,
                "content": resource.content,
                "resource_uri": resource.resource_uri,
                "server_id": resource.server_id.id,
                "server_name": resource.server_id.name,
                "resource_type": resource.resource_type,
                "last_fetch": resource.last_fetch,
            }}
        except Exception as exc:
            _logger.error("MCP resource read failed: %s", exc)
            return {"status": "error", "message": "Access denied or resource query failed"}

    @http.route("/api/mcp/server/<int:server_id>/fastmcp", auth="public", type="http",
                methods=["GET", "POST"], csrf=False)
    def fastmcp_proxy(self, server_id, **kwargs):
        """Return read-only endpoint metadata; this route does not proxy arbitrary payloads."""
        server = self._get_authorized_server(server_id=server_id)
        if not server:
            return request.make_json_response(
                {"status": "error", "message": "Unauthorized", "code": 401}, status=401
            )
        if server.state != "active":
            return request.make_json_response(
                {"status": "error", "message": "MCP server is not active"}, status=409
            )
        return request.make_json_response({
            "status": "success",
            "message": "FastMCP server is active",
            "server_name": server.name,
            "server_url": server.server_url,
            "port": server.port,
        })

    @http.route("/api/mcp/server/<int:server_id>/health", auth="public", type="json",
                methods=["GET"], csrf=False)
    def server_health(self, server_id, **kwargs):
        server = self._get_authorized_server(server_id=server_id)
        if not server:
            return {"status": "error", "message": "Unauthorized", "code": 401}
        service = self._get_fastmcp_service()
        if not service:
            return {"status": "error", "message": "FastMCP service unavailable"}
        try:
            health = service.health_check(server)
            return {
                "status": health.get("status", "error"),
                "data": {
                    "listening": bool(health.get("data", {}).get("listening")),
                    "registered": bool(health.get("data", {}).get("registered")),
                },
            }
        except Exception as exc:
            _logger.error("MCP health check failed: %s", exc)
            return {"status": "error", "message": "Health check failed"}
