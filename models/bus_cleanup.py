# -*- coding: utf-8 -*-
"""
bus.bus 自动清理定时任务

Odoo 18 的 @api.autovacuum 装饰器没有自动创建 cron 任务，
所以需要手动创建这个清理任务。
"""

from odoo import models, api
from datetime import datetime, timedelta


class BusBusCleanup(models.Model):
    """
    bus_bus 表清理任务

    定期清理过期的 bus_bus 记录，防止数据库膨胀。
    """
    _name = 'mcp_server.bus_cleanup'
    _description = 'bus.bus 清理任务'
    _auto = False  # 不创建数据库表

    @api.model
    def cleanup_bus_bus(self):
        """
        清理过期的 bus_bus 记录

        保留最近 1 小时的记录，删除更早的数据。
        这与 Odoo 默认的 gc_retention_seconds (24小时) 不同，
        我们使用更短的保留时间以减少数据库占用。
        """
        retention_hours = int(
            self.env['ir.config_parameter']
            .sudo()
            .get_param('mcp_server.bus_cleanup_retention_hours', 1)
        )
        cutoff_time = datetime.now() - timedelta(hours=retention_hours)

        self.env.cr.execute(
            "DELETE FROM bus_bus WHERE create_date < %s",
            (cutoff_time,)
        )
        deleted_count = self.env.cr.rowcount

        if deleted_count > 0:
            self.env['ir.logging'].sudo().create({
                'name': 'bus_bus cleanup',
                'type': 'server',
                'level': 'INFO',
                'message': f'清理了 {deleted_count} 条过期的 bus_bus 记录',
                'path': 'bus_cleanup',
                'func': 'cleanup_bus_bus',
            })

        return deleted_count
