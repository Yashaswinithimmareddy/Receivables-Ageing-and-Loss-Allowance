# Task 3: Receivables Ageing and Loss Allowance

> **For your certificate you only need the steps in START-HERE.md.** This file describes the full project. It is optional.

Torodo Internship · Finance · Task 3 · Level: Applied · about 19 hours

## The situation

Peetalika Homeware Pvt Ltd (fictional) sells kitchenware on credit to 68 customers in India: distributors, retail chains, online sellers and hotel supply firms. At the end of November 2026 they owe the company about Rs 21 crore.

Two things changed this autumn:

1. **The old billing system was switched off on 31 October.** It used to print a customer ageing every month. The new system exports only raw invoices, receipts, credit notes and write-offs. Someone has to rebuild the ageing from those files.
2. **The CFO has approved a new loss allowance policy.** Until October, the company provided a flat 25% on invoices 91-180 days overdue and 100% on anything older. From November, the allowance must be based on the company's own loss history (a provision matrix built from roll rates), with specific provisions for customers who are clearly in trouble.

The CFO also wants a short list of the 15 accounts the collections team should chase first.

The statutory auditors will visit in January, so your numbers must agree with the general ledger. Your method must be clear enough for someone else to check.

## What's in the kit

| File | What it is |
| --- | --- |
| `ecl_policy.md` | **Read this first.** Part A: how to rebuild the ledger (due dates, receipts, TDS, returned cheques, credit notes, write-offs, unapplied amounts). Part B: ageing buckets. Part C: the new loss allowance (roll rates, loss rates, forward-looking adjustment, specific provisions, the accounting entry, the old method). Part D: DSO. Ends with a worked example. |
| `customers.csv` | 68 customers: `customer_code`, `customer_name`, `segment`, `city`, `credit_terms_days`, `deducts_tds`, `customer_since`, `status`. |
| `opening_open_items_31mar2025.csv` | 733 invoices still unpaid on 31 March 2025: `invoice_no`, `invoice_date`, `customer_code`, `due_date`, `open_balance`. Your starting point. |
| `sales_invoices_apr2025_nov2026.csv` | 5,458 invoices from 1 April 2025 to 30 November 2026: `invoice_no`, `invoice_date`, `customer_code`, `invoice_amount` (including GST, whole rupees), `scheme_code`. |
| `receipts_apr2025_nov2026.csv` | 5,591 receipt lines: `receipt_no`, `receipt_date`, `paid_by_customer`, `applied_to_invoice`, `amount_received`, `tds_deducted`, `mode`, `remarks`. One receipt can have several lines. |
| `credit_notes_apr2025_nov2026.csv` | 216 credit notes: `credit_note_no`, `credit_note_date`, `customer_code`, `against_invoice`, `amount`, `reason`. |
| `write_offs_apr2025_nov2026.csv` | 46 approved write-offs: `write_off_no`, `write_off_date`, `customer_code`, `invoice_no`, `amount`, `approved_by`. |
| `ageing_snapshots_may2025_oct2026.csv` | The old system's month-end ageing, 31 May 2025 to 31 Oct 2026: `snapshot_date`, `customer_code`, `bucket`, `balance` (one row per customer per bucket with a balance). Use it for roll rates. |
| `gl_control_nov2026.md` | The trial balance extract: the control account balance at 30 November, the allowance at 31 October, and the manual journals posted to the control account in November. |
| `collection_notes_nov2026.md` | The credit controller's notes for November. Some notes change the numbers. Others don't. |
| `ageing_template.csv`, `provision_matrix_template.csv`, `collections_list_template.csv` | Column headings for three of your outputs. |

All amounts are whole rupees. Real data is messy, and so is this.

## Steps

1. **Read the policy.** Read `ecl_policy.md` in full. Note every rule that changes a balance or a due date.
2. **Rebuild the ledger to 30 November 2026.** Start from the opening open items. Then apply every invoice, credit note, receipt (including TDS), cheque reversal and write-off in date order, using the allocation rules. Keep a data issues log: every problem you found in the files, how many rows it affected and what you did.
3. **Agree to the books.** Add any items posted outside the billing system. Show that your total equals the control balance in `gl_control_nov2026.md`. If it doesn't, find and explain every rupee of difference.
4. **Age it.** Produce a customer-wise ageing at 30 November 2026 with the nine buckets in the policy (use `ageing_template.csv`) and a summary by bucket and by segment.
5. **Measure the history.** Check the snapshot file, and record anything you fix. Chart the monthly roll rates for each bucket, then calculate the pooled roll rates for the 12 transitions from 31 Oct 2025 to 31 Oct 2026.
6. **Build the provision matrix.** Turn roll rates into loss rates, apply the 1.25 Hotel supply adjustment, and fill in `provision_matrix_template.csv`.
7. **Calculate the allowance.** Work out specific provisions from the collection notes, remove those balances from the pool, and calculate the collective provision. Add them up, compare with the old method at 30 November and with the 31 October allowance, and write the journal entry for November.
8. **Track DSO.** Calculate DSO for each month-end from June to November 2026 and plot it.
9. **Rank the collections list.** Choose the 15 accounts to chase first. Fill in `collections_list_template.csv` with a reason and a concrete next action for each. Customers with specific provisions can be on the list, but say what is different about chasing them.
10. **Write the memo.** At most one and a half pages, to the CFO: the allowance and the November charge, what drives it, how sensitive it is to the 85% figure and the hotel adjustment (show at least one alternative), DSO trend, and the three actions you recommend.

## Deliverables

One public link to a GitHub repository (preferred) or a Google Drive folder, containing:

- your notebook (`.ipynb` with outputs visible), script(s) or spreadsheet, with a short `README.md` saying how to rerun it
- `ageing_30nov2026.csv` (customer-wise) and a bucket and segment summary
- `control_reconciliation.md`: your total vs the control balance, with every difference explained
- `data_issues_log.md`
- `roll_rates.csv` (monthly and pooled) and a chart of monthly roll rates
- `provision_matrix.csv` and `ecl_30nov2026.csv` (collective by segment and bucket, plus specific provisions)
- `journal_entry.md`: the November entry and a comparison with the old method
- `dso.csv` and a DSO chart
- `collections_list.csv`
- `memo.md` (one and a half pages at most)

## How to submit

Make the repository public, or share the Drive folder as "Anyone with the link can view". Open the link in a private or incognito window to check it works without signing in. Paste the link into the Task 3 box on your Torodo dashboard. Do not upload files to Torodo. A person reviews every submission within 24 hours. If something needs fixing, you'll get specific notes and can resubmit.

## Acceptance criteria

Your reviewer will check:

1. The link opens without a login and all the deliverables are there. The work can be rerun from the README.
2. Your ageing total agrees with the control balance at 30 November. Every difference you found is explained in `control_reconciliation.md`.
3. Each bucket total is within 3% (or Rs 50,000, whichever is larger) of the reviewer's reference. This tests due dates, TDS, write-offs, returned cheques and allocation.
4. Roll rates are pooled over the 12 stated transitions. Problems in the snapshot file are found, fixed and logged. Loss rates go up as invoices get older, and none is above 100%.
5. The total allowance is within ±5% of the reviewer's reference. Specific provisions are taken out of the pool, and the Hotel supply adjustment is applied.
6. The journal entry books only the change from the 31 October allowance, in the right direction.
7. The collections list has 15 ranked accounts, each with a reason and a next action. The memo fits on one and a half pages, and its numbers match your files.

## Self-check before you submit

- Did any invoice end up with a negative balance, or a balance larger than the invoice?
- Did the TDS that customers deducted count as settled?
- Did the festive-scheme invoices get their 90-day due dates?
- Is any customer counted both in the pool and in a specific provision?
- If the 85% figure were 75% or 95%, how much would the allowance change?
- Could an auditor follow one customer from the opening balance to your ageing?

## Tools

Free tools only. Python 3 with pandas and matplotlib in Jupyter or Google Colab is the easiest route, because applying receipts to the oldest invoice first is a loop. Google Sheets or LibreOffice Calc can do the roll rates, provision matrix and charts if you prefer.

---

Data notice: all data is synthetic and created for Torodo. Peetalika Homeware Pvt Ltd, its customers, invoice numbers, legal events and staff are fictional. The policy is simplified for training and is not accounting advice.
