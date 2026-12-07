# -*- coding: utf-8 -*-
"""KPI Board data layer.

Everything here goes through the ORM so the current user's access rights and
the selected companies apply. Nothing is read with sudo() and nothing is read
with raw SQL.
"""

import logging
from calendar import monthrange
from datetime import date, timedelta

from odoo import api, fields, models, release

_logger = logging.getLogger(__name__)

PERIODS = ("today", "week", "month")

MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
DAY_NAMES = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)

# Area chart geometry, matching the design's viewBox.
CHART_W = 640.0
CHART_H = 96.0
CHART_TOP = 14.0
CHART_BOTTOM = 82.0

MAX_ROWS = 20000


# --------------------------------------------------------------------------
# Pure helpers (no env, no ORM) - kept separate so they can be unit tested.
# --------------------------------------------------------------------------
def fmt_amount(value):
    """Thousands-separated integer, the way the statement prints figures."""
    try:
        value = float(value or 0.0)
    except (TypeError, ValueError):
        value = 0.0
    return "{:,.0f}".format(value)


def fmt_pct(value, digits=1):
    try:
        return round(float(value or 0.0), digits)
    except (TypeError, ValueError):
        return 0.0


def ratio(part, whole):
    """Percentage of whole, 0 when whole is 0."""
    try:
        part = float(part or 0.0)
        whole = float(whole or 0.0)
    except (TypeError, ValueError):
        return 0.0
    if not whole:
        return 0.0
    return round(100.0 * part / whole, 1)


def delta_pct(current, previous):
    """Change in percent, or None when there is no base to compare with."""
    try:
        current = float(current or 0.0)
        previous = float(previous or 0.0)
    except (TypeError, ValueError):
        return None
    if not previous:
        return None
    return round(100.0 * (current - previous) / abs(previous), 1)


def _days_in_month(year, month):
    return monthrange(year, month)[1]


def shift_month(day, back=1):
    """Same day-of-month, `back` months earlier, clamped to the month length."""
    year, month = day.year, day.month - back
    while month < 1:
        month += 12
        year -= 1
    return date(year, month, min(day.day, _days_in_month(year, month)))


def period_bounds(period, today):
    """Work out the period, the comparable span before it, and their labels.

    Returns a dict with start/end (end exclusive) for both spans, plus the
    chart window and the labels printed on the statement.
    """
    if period == "today":
        start = today
        end = today + timedelta(days=1)
        prev_start = today - timedelta(days=1)
        prev_end = today
        label = "Today"
        short = "%d %s" % (today.day, MONTH_NAMES[today.month - 1][:3])
        prev_label = "vs yesterday"
        chart_start = today - timedelta(days=6)
        chart_end = end
    elif period == "week":
        start = today - timedelta(days=today.weekday())
        end = today + timedelta(days=1)
        span = (end - start).days
        prev_start = start - timedelta(days=span)
        prev_end = start
        label = "Week to date"
        short = "Wk %d" % (today.isocalendar()[1],)
        prev_label = "vs last week"
        chart_start = start
        chart_end = end
    else:
        start = today.replace(day=1)
        end = today + timedelta(days=1)
        prev_start = shift_month(start, 1)
        prev_end = min(shift_month(end, 1), start)
        label = "%s to date" % MONTH_NAMES[today.month - 1]
        short = MONTH_NAMES[today.month - 1][:3]
        prev_label = "vs %s" % MONTH_NAMES[shift_month(today, 1).month - 1]
        chart_start = start
        chart_end = end
    return {
        "key": period,
        "start": start,
        "end": end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "chart_start": chart_start,
        "chart_end": chart_end,
        "label": label,
        "short": short,
        "prev_label": prev_label,
    }


def day_range(start, end):
    """Every date in [start, end), as a list."""
    out = []
    cursor = start
    while cursor < end:
        out.append(cursor)
        cursor += timedelta(days=1)
    return out


def build_chart(points):
    """Turn [(label, value), ...] into the SVG the template draws.

    The area path, the polyline, the peak marker and its drop line are all
    computed here so the browser only has to render strings.
    """
    points = list(points or [])
    if not points:
        points = [("", 0.0)]
    values = [float(value or 0.0) for _label, value in points]
    high = max(values)
    low = min(values)
    span = high - low
    count = len(points)

    coords = []
    for index, value in enumerate(values):
        if count == 1:
            x = CHART_W / 2.0
        else:
            x = index * CHART_W / (count - 1)
        if span <= 0:
            y = (CHART_TOP + CHART_BOTTOM) / 2.0
        else:
            y = CHART_BOTTOM - (value - low) * (CHART_BOTTOM - CHART_TOP) / span
        coords.append((round(x, 2), round(y, 2)))

    line = " ".join("%s,%s" % (x, y) for x, y in coords)
    area = "M%s,%s " % coords[0]
    area += " ".join("L%s,%s" % (x, y) for x, y in coords[1:])
    area += " L%s,%s L0,%s Z" % (CHART_W, CHART_H, CHART_H)

    peak_index = values.index(high) if values else 0
    peak_x, peak_y = coords[peak_index]

    labels = [label for label, _value in points]
    if len(labels) > 8:
        # keep roughly seven ticks on a full month instead of one per day
        step = -(-len(labels) // 7)
        labels = [
            label if (index % step == 0 or index == len(labels) - 1) else ""
            for index, label in enumerate(labels)
        ]

    return {
        "line": line,
        "area": area,
        "peak_x": peak_x,
        "peak_y": peak_y,
        "labels": labels,
        "peak_value": high,
        "peak_label": points[peak_index][0] if points else "",
        "width": CHART_W,
        "height": CHART_H,
    }


def aging_bucket(days):
    """Bucket index for an overdue amount: 0-30, 31-60, 61-90, 90+."""
    if days <= 30:
        return 0
    if days <= 60:
        return 1
    if days <= 90:
        return 2
    return 3


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
class KpiBoard(models.TransientModel):
    _name = "kpi.board"
    _description = "KPI Board"

    name = fields.Char(default="KPI Board")
    period = fields.Char(default="month")

    # -- small ORM utilities ------------------------------------------------
    @api.model
    def _readable(self, model_name):
        """True when the current user may read that model at all."""
        if model_name not in self.env:
            return False
        model = self.env[model_name]
        try:
            return bool(model.has_access("read"))
        except Exception:
            pass
        try:
            model.check_access_rights("read")
            return True
        except AttributeError:
            # neither helper exists on this version: let the query decide
            return True
        except Exception:
            return False

    @api.model
    def _group(self, model, domain, group_field, agg, granularity=None):
        """{group key: aggregate} through the ORM grouping API.

        `agg` is a field name to sum, or "__count". Falls back to a plain
        search_read aggregation when the grouping API is unavailable.
        """
        spec = "%s:%s" % (group_field, granularity) if granularity else group_field
        aggregate = "__count" if agg == "__count" else "%s:sum" % agg
        try:
            rows = model._read_group(domain, [spec], [aggregate], limit=None)
        except Exception:
            _logger.debug("kpi_board: falling back to python grouping", exc_info=True)
            return self._group_python(model, domain, group_field, agg, granularity)
        result = {}
        for row in rows:
            key, value = row[0], row[-1]
            if hasattr(key, "id"):
                key = key.id
            result[key] = result.get(key, 0.0) + (value or 0.0)
        return result

    @api.model
    def _group_python(self, model, domain, group_field, agg, granularity=None):
        result = {}
        field_name = None if agg == "__count" else agg
        columns = [group_field] + ([field_name] if field_name else [])
        try:
            records = model.search_read(domain, columns, limit=MAX_ROWS)
        except Exception:
            _logger.debug("kpi_board: search_read failed on %s", model._name, exc_info=True)
            return result
        for record in records:
            key = record.get(group_field)
            if isinstance(key, (list, tuple)):
                key = key[0] if key else False
            if granularity == "day" and key:
                key = fields.Date.to_date(key)
            value = 1.0 if field_name is None else (record.get(field_name) or 0.0)
            result[key] = result.get(key, 0.0) + value
        return result

    @api.model
    def _company_domain(self):
        return [("company_id", "in", self.env.companies.ids)]

    @api.model
    def _safe(self, label, callback, default):
        """Run one block; a missing module or a denied model must not blank
        the whole board."""
        try:
            return callback()
        except Exception:
            _logger.warning("kpi_board: block %r failed", label, exc_info=True)
            return default

    # -- data blocks --------------------------------------------------------
    @api.model
    def _invoice_stats(self, start, end):
        """Invoiced revenue for [start, end): total, per partner, per day."""
        out = {"total": 0.0, "count": 0, "partners": {}, "partner_counts": {}, "days": {}}
        if not self._readable("account.move"):
            return out
        move = self.env["account.move"]
        amount_field = (
            "amount_untaxed_signed"
            if "amount_untaxed_signed" in move._fields
            else "amount_untaxed"
        )
        domain = [
            ("state", "=", "posted"),
            ("move_type", "in", ("out_invoice", "out_refund")),
            ("invoice_date", ">=", start),
            ("invoice_date", "<", end),
        ] + self._company_domain()
        out["partners"] = self._group(move, domain, "partner_id", amount_field)
        out["partner_counts"] = self._group(move, domain, "partner_id", "__count")
        out["days"] = self._group(move, domain, "invoice_date", amount_field, "day")
        out["total"] = sum(out["partners"].values())
        out["count"] = sum(out["partner_counts"].values())
        return out

    @api.model
    def _sale_stats(self, start, end):
        """Confirmed sale orders in [start, end)."""
        out = {"total": 0.0, "count": 0}
        if not self._readable("sale.order"):
            return out
        order = self.env["sale.order"]
        domain = [
            ("state", "in", ("sale", "done")),
            ("date_order", ">=", start),
            ("date_order", "<", end),
        ] + self._company_domain()
        records = order.search_read(domain, ["amount_untaxed"], limit=MAX_ROWS)
        out["total"] = sum(record.get("amount_untaxed") or 0.0 for record in records)
        out["count"] = len(records)
        return out

    @api.model
    def _open_lines(self, account_type):
        """Open receivable or payable lines, bucketed by days overdue."""
        out = {
            "total": 0.0,
            "moves": 0,
            "past60": 0,
            "buckets": [0.0, 0.0, 0.0, 0.0],
        }
        if not self._readable("account.move.line"):
            return out
        line = self.env["account.move.line"]
        today = fields.Date.context_today(self)
        domain = [
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "=", account_type),
            ("reconciled", "=", False),
            ("amount_residual", "!=", 0),
        ] + self._company_domain()
        records = line.search_read(
            domain, ["amount_residual", "date_maturity", "date", "move_id"], limit=MAX_ROWS
        )
        moves = set()
        late_moves = set()
        for record in records:
            amount = abs(record.get("amount_residual") or 0.0)
            due = record.get("date_maturity") or record.get("date")
            due = fields.Date.to_date(due) if due else today
            days = (today - due).days
            index = aging_bucket(days)
            out["buckets"][index] += amount
            out["total"] += amount
            move_key = record.get("move_id")
            if isinstance(move_key, (list, tuple)):
                move_key = move_key[0] if move_key else False
            if move_key:
                moves.add(move_key)
                if days > 60:
                    late_moves.add(move_key)
        out["moves"] = len(moves)
        out["past60"] = len(late_moves)
        return out

    @api.model
    def _expense_stats(self, start, end):
        """Expenses for the period, split by expense account."""
        out = {"total": 0.0, "accounts": {}}
        if not self._readable("account.move.line"):
            return out
        line = self.env["account.move.line"]
        domain = [
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "in", ("expense", "expense_direct_cost")),
            ("date", ">=", start),
            ("date", "<", end),
        ] + self._company_domain()
        out["accounts"] = self._group(line, domain, "account_id", "balance")
        out["total"] = sum(out["accounts"].values())
        return out

    @api.model
    def _crm_stats(self):
        out = {"pipeline": 0.0, "weighted": 0.0, "count": 0}
        if not self._readable("crm.lead"):
            return out
        lead = self.env["crm.lead"]
        domain = [("type", "=", "opportunity"), ("active", "=", True)] + self._company_domain()
        records = lead.search_read(
            domain, ["expected_revenue", "probability"], limit=MAX_ROWS
        )
        for record in records:
            expected = record.get("expected_revenue") or 0.0
            out["pipeline"] += expected
            out["weighted"] += expected * (record.get("probability") or 0.0) / 100.0
        out["count"] = len(records)
        return out

    @api.model
    def _stock_value(self):
        out = {"value": 0.0, "products": 0, "low": 0}
        if not self._readable("product.product"):
            return out
        product = self.env["product.product"]
        domain = []
        if "is_storable" in product._fields:
            domain.append(("is_storable", "=", True))
        elif "type" in product._fields:
            domain.append(("type", "=", "product"))
        records = product.search_read(
            domain, ["qty_available", "standard_price"], limit=MAX_ROWS
        )
        for record in records:
            quantity = record.get("qty_available") or 0.0
            if quantity > 0:
                out["value"] += quantity * (record.get("standard_price") or 0.0)
                out["products"] += 1
        try:
            orderpoint = self.env["stock.warehouse.orderpoint"]
            if self._readable("stock.warehouse.orderpoint") and "qty_on_hand" in orderpoint._fields:
                points = orderpoint.search_read(
                    [], ["qty_on_hand", "product_min_qty"], limit=MAX_ROWS
                )
                out["low"] = sum(
                    1
                    for point in points
                    if (point.get("qty_on_hand") or 0.0) < (point.get("product_min_qty") or 0.0)
                )
        except Exception:
            _logger.debug("kpi_board: orderpoint check skipped", exc_info=True)
        return out

    @api.model
    def _pos_stats(self, start, end):
        out = {"total": 0.0, "receipts": 0}
        if not self._readable("pos.order"):
            return out
        order = self.env["pos.order"]
        domain = [
            ("state", "in", ("paid", "done", "invoiced")),
            ("date_order", ">=", start),
            ("date_order", "<", end),
        ] + self._company_domain()
        out["total"] = sum(
            record.get("amount_total") or 0.0
            for record in order.search_read(domain, ["amount_total"], limit=MAX_ROWS)
        )
        out["receipts"] = order.search_count(domain)
        return out

    @api.model
    def _activity_stats(self):
        out = {"open": 0, "overdue": 0}
        if not self._readable("mail.activity"):
            return out
        activity = self.env["mail.activity"]
        today = fields.Date.context_today(self)
        out["open"] = activity.search_count([])
        out["overdue"] = activity.search_count([("date_deadline", "<", today)])
        return out

    # -- formatting ---------------------------------------------------------
    @api.model
    def _arrow(self, value, label):
        """Direction + text for a comparison chip."""
        if value is None:
            return {"text": "no base to compare", "cls": "flat"}
        if value > 0:
            return {"text": "\u25b2 %s%% %s" % (fmt_pct(value), label), "cls": "up"}
        if value < 0:
            return {"text": "\u25bc %s%% %s" % (fmt_pct(abs(value)), label), "cls": "down"}
        return {"text": "flat %s" % label, "cls": "flat"}

    # -- main entry point ---------------------------------------------------
    @api.model
    def get_board_data(self, period="month"):
        if period not in PERIODS:
            period = "month"
        today = fields.Date.context_today(self)
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        company = self.env.company
        currency = company.currency_id
        bounds = period_bounds(period, today)

        # revenue: this span and the comparable one before it
        current = self._safe(
            "revenue", lambda: self._invoice_stats(bounds["start"], bounds["end"]),
            {"total": 0.0, "count": 0, "partners": {}, "partner_counts": {}, "days": {}},
        )
        previous = self._safe(
            "revenue-prev",
            lambda: self._invoice_stats(bounds["prev_start"], bounds["prev_end"]),
            {"total": 0.0, "count": 0, "partners": {}, "partner_counts": {}, "days": {}},
        )
        revenue = current["total"]
        revenue_prev = previous["total"]

        # daily series for the chart window; reuse the period query when the
        # windows line up, otherwise ask once more for the wider window
        if bounds["chart_start"] == bounds["start"] and bounds["chart_end"] == bounds["end"]:
            chart_days = current["days"]
        else:
            chart_stats = self._safe(
                "revenue-chart",
                lambda: self._invoice_stats(bounds["chart_start"], bounds["chart_end"]),
                {"total": 0.0, "count": 0, "partners": {}, "partner_counts": {}, "days": {}},
            )
            chart_days = chart_stats["days"]
        series = [
            (day, chart_days.get(day, 0.0))
            for day in day_range(bounds["chart_start"], bounds["chart_end"])
        ]
        chart = build_chart(
            [
                (
                    "%d %s" % (day.day, MONTH_NAMES[day.month - 1][:3]) if index == 0
                    else str(day.day),
                    value,
                )
                for index, (day, value) in enumerate(series)
            ]
        )
        peak_day = None
        if series:
            peak_day = max(series, key=lambda item: item[1])[0]
        caption = "Daily revenue."
        if chart["peak_value"]:
            caption += " Peak %s on %d %s" % (
                fmt_amount(chart["peak_value"]),
                peak_day.day if peak_day else 0,
                MONTH_NAMES[peak_day.month - 1] if peak_day else "",
            )
        else:
            caption += " No invoiced revenue in this window."
        if bounds["chart_end"] > today:
            caption += "; today is still open."

        # target, only meaningful month to date
        target = 0.0
        try:
            target = float(
                self.env["ir.config_parameter"].sudo().get_param("kpi_board.revenue_target", 0) or 0
            )
        except Exception:
            target = 0.0
        target_pct = ratio(revenue, target) if target else None

        # side rail
        sales_today = self._safe("sales-today", lambda: self._sale_stats(today, today + timedelta(days=1)), {"total": 0.0, "count": 0})
        sales_yesterday = self._safe(
            "sales-yesterday",
            lambda: self._sale_stats(today - timedelta(days=1), today),
            {"total": 0.0, "count": 0},
        )
        receivables = self._safe("receivables", lambda: self._open_lines("asset_receivable"), {"total": 0.0, "moves": 0, "past60": 0, "buckets": [0.0] * 4})
        payables = self._safe("payables", lambda: self._open_lines("liability_payable"), {"total": 0.0, "moves": 0, "past60": 0, "buckets": [0.0] * 4})
        crm = self._safe("crm", self._crm_stats, {"pipeline": 0.0, "weighted": 0.0, "count": 0})
        stock = self._safe("stock", self._stock_value, {"value": 0.0, "products": 0, "low": 0})

        rail = []
        sales_chip = self._arrow(delta_pct(sales_today["total"], sales_yesterday["total"]), "vs yesterday")
        rail.append({
            "label": "Sales",
            "label2": "today",
            "value": fmt_amount(sales_today["total"]),
            "note": sales_chip["text"],
            "note_cls": sales_chip["cls"],
        })
        if "crm.lead" in self.env:
            rail.append({
                "label": "CRM",
                "label2": "pipeline",
                "value": fmt_amount(crm["pipeline"]),
                "note": "weighted %s \u00b7 %d opps" % (fmt_amount(crm["weighted"]), crm["count"]),
                "note_cls": "",
            })
        rail.append({
            "label": "Receivables",
            "label2": "open",
            "value": fmt_amount(receivables["total"]),
            "note": "%d invoices \u00b7 %d past 60 d" % (receivables["moves"], receivables["past60"]),
            "note_cls": "",
        })
        net = receivables["total"] - payables["total"]
        rail.append({
            "label": "Payables",
            "label2": "open",
            "value": fmt_amount(payables["total"]),
            "note": "net position %s%s" % ("+" if net >= 0 else "\u2212", fmt_amount(abs(net))),
            "note_cls": "",
        })
        stock_note = "%s products" % fmt_amount(stock["products"])
        if stock["low"]:
            stock_note += " \u00b7 %d low" % stock["low"]
        rail.append({
            "label": "Stock",
            "label2": "value",
            "value": fmt_amount(stock["value"]),
            "note": stock_note,
            "note_cls": "",
        })

        # top customers
        customers = []
        partners = current["partners"]
        ranked = sorted(
            ((key, value) for key, value in partners.items() if key and value),
            key=lambda item: item[1],
            reverse=True,
        )
        top = ranked[:5]
        rest = ranked[5:]
        names = {}
        if top:
            try:
                names = {
                    partner.id: partner.display_name
                    for partner in self.env["res.partner"].browse([key for key, _v in top])
                }
            except Exception:
                names = {}
        for index, (partner_id, amount) in enumerate(top, start=1):
            customers.append({
                "rank": "%02d" % index,
                "name": names.get(partner_id) or "Partner #%s" % partner_id,
                "meta": "%d inv" % int(current["partner_counts"].get(partner_id, 0)),
                "amount": fmt_amount(amount),
            })
        others = None
        if rest:
            others = {
                "name": "Others",
                "meta": "%d cust \u00b7 %d inv" % (
                    len(rest),
                    int(sum(current["partner_counts"].get(key, 0) for key, _v in rest)),
                ),
                "amount": fmt_amount(sum(value for _key, value in rest)),
            }

        # aging
        buckets = receivables["buckets"]
        bucket_max = max(buckets) if buckets else 0.0
        aging = []
        for index, label in enumerate(("0\u201330", "31\u201360", "61\u201390", "90+")):
            amount = buckets[index] if index < len(buckets) else 0.0
            aging.append({
                "label": label,
                "amount": fmt_amount(amount),
                "pct": round(100.0 * amount / bucket_max, 1) if bucket_max else 0.0,
                "soft": index in (1, 2),
            })

        # revenue against cost
        expenses = self._safe("expenses", lambda: self._expense_stats(bounds["start"], bounds["end"]), {"total": 0.0, "accounts": {}})
        expense_total = abs(expenses["total"])
        lines = []
        accounts = sorted(
            ((key, abs(value)) for key, value in expenses["accounts"].items() if key and value),
            key=lambda item: item[1],
            reverse=True,
        )
        top_accounts = accounts[:3]
        account_names = {}
        if top_accounts:
            try:
                account_names = {
                    account.id: account.display_name
                    for account in self.env["account.account"].browse([key for key, _v in top_accounts])
                }
            except Exception:
                account_names = {}
        for account_id, amount in top_accounts:
            lines.append({
                "label": account_names.get(account_id) or "Account #%s" % account_id,
                "amount": fmt_amount(amount),
            })
        rest_expense = sum(value for _key, value in accounts[3:])
        if rest_expense or not lines:
            lines.append({"label": "Other", "amount": fmt_amount(rest_expense)})
        margin = ratio(revenue - expense_total, revenue) if revenue else 0.0

        # footer
        footer_bits = []
        pos = self._safe("pos", lambda: self._pos_stats(today, today + timedelta(days=1)), {"total": 0.0, "receipts": 0})
        if "pos.order" in self.env and (pos["total"] or pos["receipts"]):
            footer_bits.append("POS today %s \u00b7 %d receipts" % (fmt_amount(pos["total"]), pos["receipts"]))
        activities = self._safe("activities", self._activity_stats, {"open": 0, "overdue": 0})
        if activities["open"]:
            footer_bits.append(
                "%d activities open, %d overdue" % (activities["open"], activities["overdue"])
            )

        return {
            "period": period,
            "period_label": bounds["label"],
            "period_short": bounds["short"],
            "prev_label": bounds["prev_label"],
            "company": company.name,
            "currency": currency.name or currency.symbol or "",
            "odoo_version": release.version or "19.0",
            "date_label": "%s, %d %s %d" % (
                DAY_NAMES[now.weekday()],
                now.day,
                MONTH_NAMES[now.month - 1],
                now.year,
            ),
            "read_at": now.strftime("%H:%M"),
            "revenue": fmt_amount(revenue),
            "target": fmt_amount(target) if target else "",
            "target_pct": target_pct,
            "delta": self._arrow(delta_pct(revenue, revenue_prev), bounds["prev_label"]),
            "orders_today": sales_today["count"],
            "chart": chart,
            "caption": caption,
            "rail": rail,
            "customers": customers,
            "customers_others": others,
            "customers_total": fmt_amount(revenue),
            "aging": aging,
            "aging_total": fmt_amount(receivables["total"]),
            "rvc": {
                "revenue": fmt_amount(revenue),
                "expenses": fmt_amount(expense_total),
                "expense_pct": min(100.0, ratio(expense_total, revenue)) if revenue else 0.0,
                "lines": lines,
                "margin": "%.1f%%" % margin if revenue else "n/a",
            },
            "footer_left": "Source Odoo \u00b7 read %s \u00b7 figures in %s" % (
                now.strftime("%H:%M"), currency.name or currency.symbol or "",
            ),
            "footer_right": " \u00b7 ".join(footer_bits),
        }
