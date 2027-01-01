from odoo.tests.common import TransactionCase

from odoo.addons.mcp_server.controllers.main import MCPServerController


class TestLegacyGraphQLDisabled(TransactionCase):

    def test_graphql_http_routes_are_removed(self):
        self.assertFalse(hasattr(MCPServerController, "graphql_http"))
        self.assertFalse(hasattr(MCPServerController, "graphql_http_fallback"))
        self.assertFalse(hasattr(MCPServerController, "graphql_http_explicit"))

    def test_remote_server_start_stop_routes_are_removed(self):
        self.assertFalse(hasattr(MCPServerController, "start_fastmcp_server"))
        self.assertFalse(hasattr(MCPServerController, "stop_fastmcp_server"))
