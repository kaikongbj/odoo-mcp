# -*- coding: utf-8 -*-
"""MCP 工具字段名预校验单测 —— loop-odoo-dev R875（v18.0.2.2.0）

覆盖：
- `_collect_domain_field_names`：嵌套域跳过 '&' '|' '!' 逻辑算子，取出叶子字段名
- `_validate_model_field_names`：无效字段抛 ValueError 且带可用字段清单（调用方可自纠）
- `_query_odoo_model_impl`：无效字段（res.users.apikeys.key）→ 明确错误；有效字段 → 正常返回
- `_create_odoo_record_impl`：无效字段 → 明确错误（不触达 ORM）
- 点号遍历域（parent_id.name）不误报
"""
from odoo.tests import TransactionCase, tagged

from odoo.addons.mcp_server.services.fast_mcp_service import (
    FastMCPService,
    _collect_domain_field_names,
    _validate_model_field_names,
)


@tagged('post_install', '-at_install')
class TestFieldValidation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        # 实例方法只需 self 上有 _query/_create impl，构造一个最小宿主对象即可
        cls.svc = FastMCPService.__new__(FastMCPService)

    # ------------------------------------------------------------------
    # 1. domain 字段名收集
    # ------------------------------------------------------------------
    def test_01_collect_domain_field_names(self):
        domain = [
            "&", "|",
            ["name", "ilike", "abc"],
            ["is_company", "=", True],
            "!", ["customer_rank", ">", 0],
        ]
        self.assertEqual(
            sorted(_collect_domain_field_names(domain)),
            ["customer_rank", "is_company", "name"],
        )
        self.assertEqual(_collect_domain_field_names([]), [])
        self.assertEqual(_collect_domain_field_names(None), [])

    # ------------------------------------------------------------------
    # 2. 校验器
    # ------------------------------------------------------------------
    def test_02_validator_valid_and_invalid(self):
        model_obj = self.env["res.users.apikeys"]
        # 有效字段不抛
        _validate_model_field_names(model_obj, ["name", "user_id"], "查询")
        # 无效字段：抛 ValueError，错误里带可用字段清单
        with self.assertRaises(ValueError) as ctx:
            _validate_model_field_names(model_obj, ["key"], "查询")
        msg = str(ctx.exception)
        self.assertIn("不存在", msg)
        self.assertIn("可用字段", msg)
        self.assertIn("create_date", msg)
        # 不应泄漏 ORM 原生报错
        self.assertNotIn("Invalid field", msg)

    # ------------------------------------------------------------------
    # 3. 查询实现：无效字段 → 明确错误；有效字段 → 正常
    # ------------------------------------------------------------------
    def test_03_query_invalid_field_gives_actionable_error(self):
        # 无效字段（res.users.apikeys.key）由预校验拦下，不触达 ORM
        with self.assertRaises(ValueError) as ctx:
            self.svc._query_odoo_model_impl(
                self.env, "res.users.apikeys",
                domain='[["key", "=", "bedd6d640c2a2cd761b5a7db4676c937368d5aa2d483d60ae178029a706db017"]]',
            )
        self.assertIn("key", str(ctx.exception))
        self.assertIn("可用字段", str(ctx.exception))

    def test_04_query_valid_domain_and_fields(self):
        result = self.svc._query_odoo_model_impl(
            self.env, "res.users", domain='[["id", "=", 2]]', fields='["name", "login"]'
        )
        self.assertEqual(result["status"], "success")
        self.assertGreaterEqual(result["data"]["count"], 1)
        self.assertEqual(result["data"]["fields"], ["name", "login"])

    def test_05_query_dotted_domain_not_flagged(self):
        # 点号遍历域只校验首段，不应误报
        result = self.svc._query_odoo_model_impl(
            self.env, "res.partner", domain='[["parent_id.name", "=", "___no_such___"]]',
            fields='["name"]', limit=5,
        )
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["data"]["count"], 0)

    # ------------------------------------------------------------------
    # 4. 创建实现：无效字段 → 明确错误（不触达 ORM，不写任何记录）
    # ------------------------------------------------------------------
    def test_06_create_invalid_field_rejected_before_orm(self):
        before = self.env["res.users"].search_count([])
        with self.assertRaises(ValueError) as ctx:
            self.svc._create_odoo_record_impl(
                self.env, "res.users", {"login": "r875-test", "group_ids": [1]}
            )
        msg = str(ctx.exception)
        self.assertIn("group_ids", msg)
        self.assertIn("可用字段", msg)
        # 零写入断言：创建被拦截，用户数不变
        self.assertEqual(self.env["res.users"].search_count([]), before)

    def test_07_create_valid_field_works(self):
        rec = self.env["res.users"].create(
            {"login": "r875-mcp-fieldcheck", "name": "R875"}
        )
        self.assertTrue(rec.exists())
        rec.unlink()
