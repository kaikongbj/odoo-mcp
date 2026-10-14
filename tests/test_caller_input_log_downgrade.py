# -*- coding: utf-8 -*-
"""工具边界日志分流单测 —— loop-odoo-dev R876（v18.0.2.3.0）

背景：R875 在 `_safe_execute_with_env` 已把调用方输入类错误（ValueError）降级 WARNING，
但异常会重新抛出到工具边界，边界处的 `except Exception` 又按 ERROR 记一条，
导致同一输入错误 WARNING + ERROR 双记、把调用方失误污染成系统级 ERROR 口径。

覆盖：
- `_log_tool_failure`：带 `_caller_input_error` 标记 → WARNING；无标记 → ERROR
- `_safe_execute_with_env`：ValueError → 打标记 + WARNING（且不记 ERROR）；非 ValueError → ERROR 且不打标记
- 端到端：真实查询实现抛的字段错误经统一入口后，在边界只记 WARNING
"""
import asyncio
import logging

from odoo.tests import TransactionCase, tagged

from odoo.addons.mcp_server.services.fast_mcp_service import (
    FastMCPService,
    _log_tool_failure,
)

LOGGER = "odoo.addons.mcp_server.services.fast_mcp_service"


class _RaisingDBManager:
    """最小桩：execute_with_env 直接调用操作函数，让异常原样冒泡。"""

    def with_user(self, uid):
        return self

    async def execute_with_env(self, operation, *args, **kwargs):
        return operation(*args, **kwargs)


@tagged('post_install', '-at_install')
class TestCallerInputLogDowngrade(TransactionCase):

    def _new_svc(self):
        svc = FastMCPService.__new__(FastMCPService)
        svc.db_manager = _RaisingDBManager()
        return svc

    # ------------------------------------------------------------------
    # 1. 分类器
    # ------------------------------------------------------------------
    def test_01_flagged_valueerror_logs_warning_only(self):
        e = ValueError("字段 key 在模型 'res.users.apikeys' 上不存在")
        setattr(e, "_caller_input_error", True)
        with self.assertLogs(LOGGER, level="WARNING") as cm:
            _log_tool_failure(e, "查询Odoo模型失败: 字段 key 不存在")
        self.assertTrue(cm.records)
        self.assertTrue(
            all(r.levelno == logging.WARNING for r in cm.records),
            "调用方输入类错误不应产生 ERROR 记录: %s" % [r.levelno for r in cm.records],
        )

    def test_02_unflagged_exception_stays_error(self):
        e = RuntimeError("SafeDatabaseManager 未初始化")
        with self.assertLogs(LOGGER, level="WARNING") as cm:
            _log_tool_failure(e, "查询Odoo模型失败: boom")
        self.assertTrue(
            any(r.levelno >= logging.ERROR for r in cm.records),
            "系统级故障必须保持 ERROR 记录",
        )

    # ------------------------------------------------------------------
    # 2. 统一入口标记
    # ------------------------------------------------------------------
    def test_03_safe_execute_flags_valueerror(self):
        svc = self._new_svc()

        def op():
            raise ValueError("模型 'nope' 不存在于Odoo中")

        with self.assertLogs(LOGGER, level="WARNING") as cm:
            with self.assertRaises(ValueError) as ctx:
                asyncio.run(svc._safe_execute_with_env(op))
        self.assertTrue(getattr(ctx.exception, "_caller_input_error", False))
        self.assertTrue(
            all(r.levelno == logging.WARNING for r in cm.records),
            "ValueError 在统一入口不应记 ERROR",
        )

    def test_04_safe_execute_keeps_error_for_system_fault(self):
        svc = self._new_svc()

        def op():
            raise RuntimeError("连接池耗尽")

        with self.assertLogs(LOGGER, level="WARNING") as cm:
            with self.assertRaises(RuntimeError) as ctx:
                asyncio.run(svc._safe_execute_with_env(op))
        self.assertFalse(getattr(ctx.exception, "_caller_input_error", False))
        self.assertTrue(any(r.levelno >= logging.ERROR for r in cm.records))

    # ------------------------------------------------------------------
    # 3. 端到端：真实查询实现 → 统一入口 → 边界分类器
    # ------------------------------------------------------------------
    def test_05_end_to_end_bad_field_logs_warning_only(self):
        svc = self._new_svc()

        def op():
            return svc._query_odoo_model_impl(
                self.env, "res.users.apikeys", domain='[["key", "=", "x"]]'
            )

        with self.assertLogs(LOGGER, level="WARNING") as cm:
            with self.assertRaises(ValueError) as ctx:
                asyncio.run(svc._safe_execute_with_env(op))
            # 边界处按同一分类器记录（模拟工具 except Exception 分支）
            _log_tool_failure(ctx.exception, "查询Odoo模型失败: %s" % ctx.exception)
        self.assertIn("可用字段", str(ctx.exception))
        self.assertTrue(
            all(r.levelno == logging.WARNING for r in cm.records),
            "同一输入错误在入口与边界都不得记 ERROR: %s" % [r.levelno for r in cm.records],
        )
