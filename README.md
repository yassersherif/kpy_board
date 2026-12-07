# KPI Board

A single screen of live business numbers for Odoo 19, laid out like a printed financial statement instead of a wall of coloured cards.

Paper background, serif figures, hairline rules, one oxblood accent.

![KPI Board](screenshot.png)

## What it is

KPI Board is an Odoo addon that puts revenue, receivables, cost and margin on one page and reads them from your own database every time you open it.

Nothing is cached, nothing is typed in by hand, and there is no separate reporting database to keep in sync.

## Features

- **Today / Week / Month switcher.** Each period is compared against the same span one step earlier, so a week to date is measured against last week to date, not against a full month.
- **Lead revenue figure** with a daily area chart. The peak day is marked and the caption names it.
- **Top customers**, ranked by invoiced revenue, with the remainder rolled into one line so the total always reconciles.
- **Receivables aging** in four buckets, with the invoice count and how much sits past 60 days.
- **Revenue against cost**, with the three largest expense accounts by name and the gross margin.
- **Side rail** with sales today, CRM pipeline, receivables, payables and stock value.
- **Print stylesheet.** Printing gives the statement without the Odoo chrome around it.
- **CSV export** of the current view.
- **Currency from the company**, multi-company aware.
- **Degrades block by block.** A missing app or a denied model blanks one card, not the page.
- **Bundled fonts**, so it looks the same on every machine instead of falling back to whatever serif the operating system has.
- **RTL aware.** The layout flips under Odoo's RTL mode.

## What each block reads

Every figure comes from the ORM, as the logged-in user, with no raw SQL and no `sudo()`:

| Block | What it shows | Reads from |
| --- | --- | --- |
| Lead revenue figure | Posted customer invoices and credit notes for the period, net of tax | `account.move`, `amount_untaxed_signed`, `move_type` in `out_invoice` / `out_refund`, state `posted` |
| Comparison line | The same figures for the equivalent earlier span | `account.move`, same domain with shifted dates |
| Daily chart | Revenue per day across the period | `account.move`, grouped by `invoice_date` |
| Top customers | Five largest partners by invoiced revenue, plus the remainder | `account.move`, grouped by `partner_id` |
| Receivables aging | Open receivable lines in 0-30, 31-60, 61-90 and 90+ day buckets | `account.move.line`, `amount_residual`, aged from `date_maturity` |
| Revenue against cost | Revenue, total expense, the three largest expense accounts, gross margin | `account.move.line`, grouped by `account_id` on `expense` and `expense_direct_cost` accounts |
| Sales today | Confirmed orders today, with the change against yesterday | `sale.order`, `amount_untaxed`, state `sale` or `done` |
| CRM pipeline | Open opportunities and their probability-weighted value | `crm.lead`, `expected_revenue`, `probability`, `type = opportunity` |
| Receivables and payables open | Open receivable and payable lines, and the net position | `account.move.line`, `amount_residual` |
| Stock value | Quantity on hand times cost price, and how many products sit below their reorder point | `product.product`, `qty_available`, `standard_price`; `stock.warehouse.orderpoint` |
| POS today | Takings and receipt count, shown only when there are any | `pos.order`, `amount_total`, state `paid`, `done` or `invoiced` |
| Activities | Open and overdue activities | `mail.activity`, `date_deadline` |

## Install

1. Copy the `kpi_board` folder into an addons directory that is already in `addons_path`.
2. Restart the Odoo service.
3. Turn on developer mode, open **Apps**, press **Update Apps List**, then install **KPI Board**.
4. **KPI Board** appears in the app switcher. Open it and the board loads for today.

From the command line, on a database called `mydb`:

```bash
odoo-bin -d mydb -u kpi_board --stop-after-init
```

To upgrade an existing install, replace the folder and run the same command with `-u`, or use **Upgrade** on the app in the Apps list.

## Settings

**Settings → KPI Board → Monthly revenue target.**

Sets the `x% of target` line under the lead figure. Leave it at zero and the line disappears. The target applies to the month to date only, because that is the only period it can be compared against honestly.

The value is stored as the system parameter `kpi_board.revenue_target`.

## Permissions and multi-company

- Every block reads through the ORM as the current user. Access rights, record rules and multi-company rules all apply, so a user sees figures from the records they are allowed to see and no more.
- Before each block runs, the module checks that the user may read the model. If not, the block is skipped and the page still loads.
- The only privileged read is the revenue target, a system parameter.
- Amounts come from the companies selected in the company switcher, and are expressed in the current company's currency.

## Requirements

- Odoo 19.0, Community or Enterprise.
- `base`, `web`, `account`, `sale` and `stock`, all in the standard distribution.
- `crm` is optional. Without it, the pipeline card is left out.
- `point_of_sale` is optional. Without it, the POS line in the footer does not appear.
- No Python packages outside the standard library. The fonts ship with the module.

## Tests

```bash
odoo-bin -d mydb -u kpi_board --test-tags /kpi_board --stop-after-init
```

The tests cover the period arithmetic, number formatting, and that the dashboard endpoint returns a complete payload on an empty database.

## Not done yet

- **Odoo 19 only.** Developed and installed on Odoo 19.0. It has not been tried on 14.0 through 18.0, and the manifest, the ORM calls and the asset bundle all assume 19. Treat it as a 19 module.
- **No currency conversion.** With more than one company selected in the company switcher, amounts are added as they stand. For an exact statement, work in a single company.
- **Stock value is an approximation.** Quantity on hand times cost price, not the stock valuation report. For the accounting figure, that is a different query against `stock.valuation.layer`.
- **No drill-down.** The figures are a summary. Clicking a number does not open the records behind it yet.
- **No history.** Every figure is read live when the page opens. Nothing is snapshotted, so there is no trend beyond the comparison line.
- **Large databases.** Blocks that need record sets are capped at 20,000 rows each. On a very large database, the first load takes a moment.
- **English only.** The interface is English. The Arabic line in the masthead is part of the design, not a translation.

## Licence

LGPL-3.

The bundled fonts, Inter, Instrument Serif and Cairo, are under the SIL Open Font License. Their licence files sit next to them in `static/src/fonts/`.
