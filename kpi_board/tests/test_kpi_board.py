# -*- coding: utf-8 -*-
from datetime import date

from odoo.tests import TransactionCase, tagged

from odoo.addons.kpi_board.models.kpi_board import (
    aging_bucket,
    build_chart,
    delta_pct,
    fmt_amount,
    period_bounds,
    ratio,
)


@tagged("post_install", "-at_install")
class TestKpiBoard(TransactionCase):
    def test_fmt_amount(self):
        self.assertEqual(fmt_amount(3418900), "3,418,900")
        self.assertEqual(fmt_amount(0), "0")
        self.assertEqual(fmt_amount(None), "0")

    def test_aging_bucket(self):
        self.assertEqual(aging_bucket(-5), 0)
        self.assertEqual(aging_bucket(30), 0)
        self.assertEqual(aging_bucket(31), 1)
        self.assertEqual(aging_bucket(60), 1)
        self.assertEqual(aging_bucket(61), 2)
        self.assertEqual(aging_bucket(90), 2)
        self.assertEqual(aging_bucket(91), 3)

    def test_ratio_and_delta(self):
        self.assertEqual(ratio(3418900, 3600000), 95.0)
        self.assertEqual(ratio(1, 0), 0.0)
        self.assertEqual(delta_pct(184250, 163900), 12.4)
        self.assertIsNone(delta_pct(10, 0))

    def test_period_bounds_month(self):
        bounds = period_bounds("month", date(2026, 12, 7))
        self.assertEqual(bounds["start"], date(2026, 12, 1))
        self.assertEqual(bounds["prev_start"], date(2026, 11, 1))
        # November to date covers the same seven days as December to date
        self.assertEqual((bounds["prev_end"] - bounds["prev_start"]).days, 7)
        self.assertEqual((bounds["end"] - bounds["start"]).days, 7)

    def test_period_bounds_week_starts_monday(self):
        bounds = period_bounds("week", date(2026, 12, 7))
        self.assertEqual(bounds["start"].weekday(), 0)

    def test_chart_geometry(self):
        chart = build_chart([("a", 1), ("b", 4), ("c", 2)])
        self.assertEqual(chart["peak_label"], "b")
        self.assertTrue(chart["area"].endswith("Z"))
        self.assertEqual(len(chart["line"].split()), 3)
        # a flat series must not divide by zero
        flat = build_chart([("a", 0), ("b", 0)])
        self.assertTrue(0 < flat["peak_y"] < 96)
        self.assertTrue(build_chart([])["line"])

    def test_payload_shape(self):
        data = self.env["kpi.board"].get_board_data("month")
        for key in ("revenue", "customers", "aging", "rvc", "rail", "chart", "caption"):
            self.assertIn(key, data)
        self.assertEqual(len(data["aging"]), 4)
        self.assertIn("margin", data["rvc"])
        self.assertTrue(data["footer_left"])

    def test_all_periods(self):
        board = self.env["kpi.board"]
        for period in ("today", "week", "month"):
            data = board.get_board_data(period)
            self.assertEqual(data["period"], period)
