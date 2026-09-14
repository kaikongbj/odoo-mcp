# -*- coding: utf-8 -*-
import json

from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestHealthEndpoint(HttpCase):
    def setUp(self):
        super().setUp()
        self.server = self.env['mcp.server'].sudo().create({
            'name': 'HealthCheck Server',
            'server_url': 'https://mcp.example.com',
            'api_key': 'health-key-456',
            'state': 'active',
        })

    def _open_json(self, url):
        # type='json' 路由要求 JSON mimetype 且非空 body（dispatcher 层校验）；
        # methods=['GET'] 限定必须 GET（url_open 的 data 参数会转 POST 被 405 拒），
        # 故直接用 opener 发 GET + JSON mimetype + body {}
        url = url if url.startswith('http') else self.base_url() + url
        res = self.opener.request(
            'GET', url, data=b'{}',
            headers={'Content-Type': 'application/json'}, timeout=30)
        try:
            body = json.loads(res.text)
        except Exception:
            return {}
        # JSON-RPC 包装取 result
        if isinstance(body, dict) and isinstance(body.get('result'), dict):
            return body['result']
        return body if isinstance(body, dict) else {}

    def test_health_unauthorized(self):
        url = f"/api/mcp/server/{self.server.id}/health"
        data = self._open_json(url)
        assert data.get('code') == 401

    def test_health_authorized(self):
        url = f"/api/mcp/server/{self.server.id}/health?api_key={self.server.api_key}"
        data = self._open_json(url)
        assert data.get('status') in ('success', 'error')  # 允许失败但格式正确
        # 若成功应包含必要字段
        if data.get('status') == 'success':
            payload = data.get('data', {})
            assert 'server_id' in payload and payload.get('server_id') == self.server.id
            assert 'port' in payload
