# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    kpi_revenue_target = fields.Float(
        string="Monthly revenue target",
        config_parameter="kpi_board.revenue_target",
        help="Shown on the KPI Board as 'x% of target' for the month to date. "
             "Leave at 0 to hide the target line.",
    )
