/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const PERIODS = [
    { key: "today", label: "Today" },
    { key: "week", label: "Week" },
    { key: "month", label: "Month" },
];

/**
 * KPI Board: one statement-style screen of live Odoo numbers.
 *
 * All figures come from a single server call so the whole page is consistent
 * as of one moment in time. The component only formats and draws.
 */
export class KpiBoard extends Component {
    static template = "kpi_board.Board";
    static props = { "*": true };

    setup() {
        this.orm = useService("orm");
        this.periods = PERIODS;
        this.state = useState({
            loading: true,
            error: false,
            period: "month",
            data: null,
        });
        onWillStart(() => this.load("month"));
    }

    async load(period) {
        this.state.loading = true;
        this.state.error = false;
        try {
            const data = await this.orm.call("kpi.board", "get_board_data", [period]);
            this.state.data = data;
            this.state.period = data.period || period;
        } catch (error) {
            this.state.error =
                (error && (error.data && error.data.message || error.message)) || String(error);
        } finally {
            this.state.loading = false;
        }
    }

    setPeriod(period) {
        if (period === this.state.period || this.state.loading) {
            return;
        }
        return this.load(period);
    }

    print() {
        window.print();
    }

    exportCsv() {
        const data = this.state.data;
        if (!data) {
            return;
        }
        const rows = [
            ["KPI Board", data.company],
            ["Period", data.period_label],
            ["Read at", data.date_label + " " + data.read_at],
            ["Currency", data.currency],
            [],
            ["Revenue", data.revenue],
            ["Orders today", data.orders_today],
            ["Comparison", data.delta.text],
            [],
            ["Top customers", "Invoices", "Amount"],
        ];
        for (const row of data.customers) {
            rows.push([row.name, row.meta, row.amount]);
        }
        if (data.customers_others) {
            rows.push([
                data.customers_others.name,
                data.customers_others.meta,
                data.customers_others.amount,
            ]);
        }
        rows.push(["All customers", "", data.customers_total]);
        rows.push([]);
        rows.push(["Receivables aging", "Amount"]);
        for (const row of data.aging) {
            rows.push([row.label, row.amount]);
        }
        rows.push(["Total open", data.aging_total]);
        rows.push([]);
        rows.push(["Revenue against cost", "Amount"]);
        rows.push(["Revenue", data.rvc.revenue]);
        rows.push(["Expenses", data.rvc.expenses]);
        for (const row of data.rvc.lines) {
            rows.push([row.label, row.amount]);
        }
        rows.push(["Gross margin", data.rvc.margin]);

        const csv = rows
            .map((row) =>
                row
                    .map((cell) => '"' + String(cell == null ? "" : cell).replace(/"/g, '""') + '"')
                    .join(",")
            )
            .join("\r\n");
        const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "kpi-board-" + data.period + ".csv";
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
    }
}

registry.category("actions").add("kpi_board.board", KpiBoard);
