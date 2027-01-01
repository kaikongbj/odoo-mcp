from types import SimpleNamespace

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

from odoo.addons.mcp_server.controllers.main import MCPServerController
from odoo.addons.mcp_server.services.fast_mcp_service import (
    FastMCPService,
    READ_ONLY_MODEL_FIELDS,
)


class _FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def register(func):
            self.tools[func.__name__] = func
            return func
        return register


class TestMCPReadOnlySecurity(TransactionCase):

    def _free_port(self):
        port = 19000
        while self.env["mcp.server"].search_count([("active", "=", True), ("port", "=", port)]):
            port += 1
        return port

    def setUp(self):
        super().setUp()
        group_user = self.env.ref("base.group_user")
        self.read_user = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "MCP Read Only Test User",
            "login": "mcp-readonly-test",
            "email": "mcp-readonly-test@example.invalid",
            "groups_id": [(6, 0, [group_user.id])],
        })
        self.server = self.env["mcp.server"].create({
            "name": "MCP Read Only Test",
            "server_url": "http://127.0.0.1",
            "port": self._free_port(),
            "api_key": "test-only-mcp-token",
            "api_user_id": self.read_user.id,
        })
        self.service = object.__new__(FastMCPService)

    def test_server_token_resolves_to_bound_non_admin_user(self):
        uid = self.service._authorize_api_key_impl(
            self.env, "test-only-mcp-token", self.server.id
        )
        self.assertEqual(uid, self.read_user.id)
        self.assertNotEqual(uid, 1)

    def test_invalid_token_is_rejected(self):
        uid = self.service._authorize_api_key_impl(
            self.env, "wrong-token", self.server.id
        )
        self.assertFalse(uid)

    def test_unbound_server_token_is_rejected(self):
        self.server.api_user_id = False
        uid = self.service._authorize_api_key_impl(
            self.env, "test-only-mcp-token", self.server.id
        )
        self.assertFalse(uid)

    def test_only_read_only_tools_are_registered(self):
        fake = _FakeMCP()
        self.service._register_default_tools(fake, SimpleNamespace(id=self.server.id))
        self.assertEqual(
            set(fake.tools),
            {
                "query_odoo_model",
                "get_odoo_record",
                "get_odoo_model_metadata",
                "get_hmi_widgets",
                "get_hmi_styles",
                "get_users",
            },
        )
        self.assertFalse(
            {"create_odoo_record", "update_odoo_record", "delete_odoo_record",
             "execute_model_method", "send_odoo_message", "graphql"} & set(fake.tools)
        )


    def test_system_administrator_cannot_be_bound(self):
        admin = self.env.ref("base.user_admin")
        with self.assertRaises(ValidationError):
            self.server.api_user_id = admin
            self.server._check_api_user_id()


    def test_legacy_privileged_http_routes_are_not_exposed(self):
        self.assertFalse(hasattr(MCPServerController, "graphql_http"))
        self.assertFalse(hasattr(MCPServerController, "graphql_http_fallback"))
        self.assertFalse(hasattr(MCPServerController, "graphql_http_explicit"))
        self.assertFalse(hasattr(MCPServerController, "start_fastmcp_server"))
        self.assertFalse(hasattr(MCPServerController, "stop_fastmcp_server"))

    def test_read_model_and_field_allowlist_excludes_sensitive_fields(self):
        self.assertIn("res.partner", READ_ONLY_MODEL_FIELDS)
        self.assertIn("account.move", READ_ONLY_MODEL_FIELDS)
        for fields in READ_ONLY_MODEL_FIELDS.values():
            self.assertFalse({"password", "api_key", "private_email"} & fields)
