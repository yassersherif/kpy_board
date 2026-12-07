# -*- coding: utf-8 -*-
{
    "name": "KPI Board",
    "version": "19.0.1.0.4",
    "category": "Productivity/Dashboard",
    "summary": "Editorial-style KPI dashboard for sales, receivables, cost and margin",
    "description": """
KPI Board
=========

A single screen of live business numbers, built as a paper-and-ink statement
rather than a wall of coloured cards.

* Lead revenue figure with a daily area chart, compared with the same span
  before (today vs yesterday, week vs last week, month vs last month).
* Top customers, receivables aging, and revenue against cost with gross margin.
* Side rail with sales today, CRM pipeline, receivables, payables and stock
  value.
* Today / Week / Month switcher, print, and CSV export.

Every figure is read through the ORM with the current user's own access
rights, restricted to the companies selected in the company switcher, and
expressed in the current company's currency. No SQL, no sudo.
""",
    "author": "Yasser Sherif",
    "website": "",
    "license": "LGPL-3",
    "depends": [
        "base",
        "web",
        "account",
        "sale",
        "stock",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/kpi_board_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "kpi_board/static/src/css/fonts.css",
            "kpi_board/static/src/css/kpi_board.css",
            "kpi_board/static/src/xml/kpi_board.xml",
            "kpi_board/static/src/js/kpi_board.js",
        ],
    },
    "images": ["static/description/icon.png"],
    "installable": True,
    "application": True,
    "auto_install": False,
}
