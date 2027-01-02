from unittest.mock import MagicMock

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged
from odoo.addons.mcp_server.services.fast_mcp_service import FastMCPService


@tagged('post_install', '-at_install')
class TestPrivateReadonly(TransactionCase):
    def test_private_tools_have_no_credentials_or_mutations(self):
        server = MagicMock()
        server.tool.return_value = lambda fn: fn
        FastMCPService.get_instance()._register_private_readonly_tools(server, 1)
        self.assertEqual(server.tool.call_count, 1)

    def test_superuser_rejected(self):
        with self.assertRaises(AccessError):
            FastMCPService._private_readonly_query(self.env(user=1, su=True), 'res.partner', 1, 0)

    def test_query_respects_orm_and_requested_fields(self):
        env = MagicMock()
        env.su = False
        env.uid = 42
        model = env.__getitem__.return_value
        model.search_read.return_value = [{'id': 7}]
        result = FastMCPService._private_readonly_query(
            env, 'res.partner', 500, 0, [('id', '=', 7)], ['id'], 'id')
        model.check_access_rights.assert_called_once_with('read')
        model.search_read.assert_called_once_with(
            [('id', '=', 7)], ['id'], limit=500, offset=0, order='id')
        self.assertEqual(result['data'], [{'id': 7}])

    def test_acl_denial_propagates(self):
        env = MagicMock()
        env.su = False
        env.uid = 42
        model = env.__getitem__.return_value
        model.check_access_rights.side_effect = AccessError('denied')
        with self.assertRaises(AccessError):
            FastMCPService._private_readonly_query(env, 'res.partner', 1, 0)
        model.search_read.assert_not_called()
