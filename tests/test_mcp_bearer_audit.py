# -*- coding: utf-8 -*-
"""REST /api/mcp/* bearer 双轨认证 + ir.logging 结构化审计 单测
—— AC-20260914-01（bead kvpac-6q17）/ R611 方案B+C（冯总 2026-09-14 拍板 loop 自主）。

覆盖：
- bearer 用户级 API Key（res.users.apikeys, scope='rpc'）→ 200；无头/垃圾 token → 401
- 既有服务器级 api_key 字段轨道回归不破坏（双轨并存）
- [mcp_audit] 审计落 ir.logging（成功带 user_id；401 记 rest.unauthorized）
- 方案A 死代码清理源码断言（不可达历史变体已移除）
"""
import datetime
import json

from odoo import fields
from odoo.tests import HttpCase, tagged

ADMIN_UID = 2  # 与 software 模块测试同口径：测试库 admin（active=True）


@tagged('post_install', '-at_install')
class TestMcpBearerAudit(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        # 真实用户级 Bearer key（事务内签发，回滚零残留）——同 software/test_channel_api 模式
        cls.bearer_key = cls.env['res.users.apikeys'].with_user(ADMIN_UID)._generate(
            None, 'r611-mcp-bearer-test',
            fields.Datetime.now() + datetime.timedelta(days=1))
        # 既有服务器级 api_key 轨道（复用演示记录的 key 语义：新建一条测试记录）
        cls.server = cls.env['mcp.server'].sudo().create({
            'name': 'R611 bearer test server',
            'server_url': 'https://mcp.example.com',
            'api_key': 'r611-server-key-test',
            'state': 'active',
        })

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _get(self, path, headers=None):
        """GET + JSON mimetype + body {}——type='json' 路由的实际调用形态
        （dispatcher 校验 mimetype 与非空 JSON body；methods=['GET'] 限定必须 GET，
        url_open 的 data 参数会转 POST 被 405 拒，故直接用 opener 发 GET）。"""
        hdrs = {'Content-Type': 'application/json'}
        hdrs.update(headers or {})
        url = path if path.startswith('http') else self.base_url() + path
        return self.opener.request('GET', url, data=b'{}', headers=hdrs, timeout=30)

    def _json(self, resp):
        raw = resp.text if hasattr(resp, 'text') else resp
        try:
            body = json.loads(raw)
        except Exception:
            return {}
        # type='json' 路由返回被 Odoo 包成 JSON-RPC 响应；取 result；http 路由直接是 dict
        if isinstance(body, dict) and 'result' in body and isinstance(body['result'], dict):
            return body['result']
        return body if isinstance(body, dict) else {}

    # ------------------------------------------------------------------
    # 方案B：bearer 双轨
    # ------------------------------------------------------------------
    def test_01_bearer_authorized_ok(self):
        """bearer 用户级 key → /api/mcp/servers 200 success（双轨新轨道）。"""
        resp = self._get('/api/mcp/servers',
                         headers={'Authorization': 'Bearer %s' % self.bearer_key})
        body = self._json(resp)
        self.assertEqual(body.get('status'), 'success')
        data = body.get('data') or []
        self.assertTrue(any(s.get('id') == self.server.id for s in data))

    def test_02_no_header_401(self):
        """无 Authorization 头 → 401（server-key 轨也无）。"""
        resp = self._get('/api/mcp/servers')
        body = self._json(resp)
        self.assertEqual(body.get('code'), 401)

    def test_03_garbage_bearer_401_no_fallback(self):
        """带了 bearer 但无效 → 401，且不回落 server-key 轨（防降级混用）。"""
        resp = self._get(
            '/api/mcp/servers?api_key=%s' % self.server.api_key,
            headers={'Authorization': 'Bearer r611-garbage-token'})
        body = self._json(resp)
        self.assertEqual(body.get('code'), 401)

    def test_04_server_key_track_regression(self):
        """既有 server api_key 轨道回归：query 参数仍放行。"""
        resp = self._get('/api/mcp/servers?api_key=%s' % self.server.api_key)
        body = self._json(resp)
        self.assertEqual(body.get('status'), 'success')

    def test_05_bearer_on_resource_endpoint(self):
        """bearer 轨在带 server_id 语义的端点同样放行（bearer 为全局用户凭证）。"""
        resp = self._get('/api/mcp/resources',
                         headers={'Authorization': 'Bearer %s' % self.bearer_key})
        body = self._json(resp)
        self.assertEqual(body.get('status'), 'success')

    # ------------------------------------------------------------------
    # 方案C：ir.logging 结构化审计
    # ------------------------------------------------------------------
    def _audit_count(self, fragment):
        model = self.env['ir.logging']
        return model.sudo().search_count(
            [('message', 'like', fragment)])

    def test_06_audit_written_on_bearer_success(self):
        """bearer 成功调用 → ir.logging 有 [mcp_audit] rest.get_servers 记录。"""
        before = self._audit_count('[mcp_audit] user_id=')
        self._get('/api/mcp/servers',
                  headers={'Authorization': 'Bearer %s' % self.bearer_key})
        after = self.env['ir.logging'].sudo().search_count(
            [('message', 'like', '[mcp_audit] user_id=')])
        self.assertGreater(after, before)
        rec = self.env['ir.logging'].sudo().search(
            [('message', 'like', 'action=rest.get_servers')], limit=1)
        self.assertTrue(rec)
        self.assertIn('user_id=%d' % ADMIN_UID, rec.message)

    def test_07_audit_written_on_401(self):
        """401 拒绝 → ir.logging 有 rest.unauthorized 审计。"""
        before = self._audit_count('action=rest.unauthorized')
        self._get('/api/mcp/servers')
        after = self._audit_count('action=rest.unauthorized')
        self.assertGreater(after, before)

    # ------------------------------------------------------------------
    # 方案A：死代码清理源码断言
    # ------------------------------------------------------------------
    def test_08_dead_code_removed(self):
        import odoo.modules.module as odoo_module
        path = odoo_module.get_module_path('mcp_server')
        svc = open(path + '/services/fast_mcp_service.py', encoding='utf-8').read()
        # 不可达历史变体标记必须为 0
        self.assertEqual(svc.count('CryptContext(schemes='), 0)
        self.assertEqual(svc.count('cr._crypt_context'), 0)
        # 函数仍唯一
        self.assertEqual(svc.count('def _authenticate_user_impl'), 1)
        self.assertEqual(svc.count('def _authorize_api_key_impl'), 1)
        # 审计函数已就位
        self.assertEqual(svc.count('def _mcp_audit_log'), 1)
