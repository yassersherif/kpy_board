# KPI Board

An editorial-style KPI dashboard for Odoo 19: one screen of live numbers laid
out like a printed financial statement instead of a wall of coloured cards.

Paper background, serif figures, hairline rules, one oxblood accent.

## What it shows

| Block | Source |
| --- | --- |
| Lead revenue figure + daily area chart | posted customer invoices and credit notes, `amount_untaxed_signed` |
| Comparison chip | the same span one period earlier (yesterday / last week / last month to date) |
| Top customers | invoiced revenue grouped by partner, top 5 plus the rest |
| Receivables aging | open receivable lines bucketed 0-30 / 31-60 / 61-90 / 90+ days past due |
| Revenue against cost | revenue, expense-account balances, top three expense accounts, gross margin |
| Side rail | sales today, CRM pipeline, receivables open, payables open, stock value |
| Footer | POS takings today, open and overdue activities |

## Install

1. Copy the `kpi_board` folder into an addons directory that is already in
   `addons_path`.
2. Restart the Odoo service.
3. Turn on developer mode, go to **Apps**, press **Update Apps List**, then
   install **KPI Board**.
4. The app appears in the app switcher as **KPI Board**.

From the command line, on a database called `mydb`:

```bash
odoo-bin -d mydb -u kpi_board --stop-after-init
```

## Settings

**Settings → KPI Board → Monthly revenue target.** Sets the `x% of target`
line under the lead figure. Leave it at 0 and the line disappears.

The target applies to the month to date only, since that is the only period it
can be compared against honestly.

## What it reads

Everything goes through the ORM. There is no `sudo()` and no raw SQL, so:

* a user only sees figures from models they are allowed to read;
* record rules and multi-company rules apply;
* the company switcher decides which companies are included;
* amounts are expressed in the current company's currency.

If a block cannot be read at all (for example CRM is not installed, or the
user has no access to stock), that block is left out or shows zero instead of
breaking the page.

## Tests

```bash
odoo-bin -d mydb -u kpi_board --test-tags /kpi_board --stop-after-init
```

The tests check the period arithmetic, the number formatting and that the
dashboard endpoint returns a complete payload on an empty database.

## Notes and limits

* **Multi-company.** With more than one company selected in the company
  switcher, amounts from each company are added as they stand, without
  currency conversion. For an exact statement, work in a single company.
* **Stock value** is quantity on hand times the product's cost price. It is a
  close approximation, not the stock valuation report. If you need the
  accounting valuation, that is a different query against
  `stock.valuation.layer`.
* **Receivables aging** uses `amount_residual` on unreconciled receivable
  lines, aged from the due date (falling back to the invoice date).
* **Expense breakdown** names come from your own chart of accounts, so the
  three largest expense accounts appear by their real names rather than
  hard-coded labels.
* **Large databases.** Some blocks read record sets and add them up in Python
  with a cap of 20,000 rows per block. On a very large database, narrow the
  period or expect the first load to take a moment.
* The UI is English; the masthead keeps the Arabic subtitle from the approved
  design, and the layout flips under Odoo's RTL mode.

## Fonts

Inter, Instrument Serif and Cairo are bundled under `static/src/fonts/`, all
under the SIL Open Font License; the licence texts sit next to the font files.
That is what keeps the statement looking the same on every machine instead of
falling back to whatever serif the operating system happens to have.

## Licence

LGPL-3.
