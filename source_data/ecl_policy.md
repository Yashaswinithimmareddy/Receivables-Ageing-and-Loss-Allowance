# Peetalika Homeware: trade receivables and loss allowance policy

Approved by the CFO, 2 November 2026. Applies from the 30 November 2026 close.

> **Training version.** This policy is written for a Torodo practice task. It follows the general idea of the simplified approach for trade receivables under Ind AS 109 (a provision matrix built from past loss experience, adjusted for current conditions), but it is shortened and simplified. It is not accounting advice for a real company.

## Part A: how to build the customer ledger

The old billing system was switched off on 31 October 2026. The new system exports raw transactions only, so the ledger must be rebuilt from the files with these rules.

**A1. Starting point.** `opening_open_items_31mar2025.csv` lists every invoice that was still unpaid on 31 March 2025, with its remaining balance and due date. Start from these balances. Earlier receipts are already taken into account.

**A2. Due dates.** Due date = invoice date + the customer's `credit_terms_days` in `customers.csv`. Exception: invoices with `scheme_code = DIWALI90` were sold under the festive scheme and are due **90 days** after the invoice date, whatever the customer's normal terms.

**A3. Order of events on the same day.** Invoices first, then credit notes, then receipts, then cheque reversals, then write-offs.

**A4. Receipts.** The amount that settles an invoice is `amount_received + tds_deducted`. Customers that deduct TDS pay slightly less than the invoice. The tax they deduct still counts as settled, because they deposit it with the tax department on our behalf.

- If `applied_to_invoice` names an invoice, settle that invoice. Invoice numbers are sometimes typed differently (separators, leading zeros, lower case). Match them to the real invoice.
- A receipt can name an invoice of a **related customer**. `paid_by_customer` is then not the invoice's customer. Settle the invoice that is named (see the collection notes).
- If the line is more than the invoice's remaining balance, or the invoice is already fully settled, apply the extra to the **invoice customer's oldest open invoices** (by invoice date, then invoice number).
- If `applied_to_invoice` is blank, apply the amount to the **payer's oldest open invoices** (FIFO).
- Anything still left over stays on the customer's account as an unapplied credit.

**A5. Returned cheques.** A row with a negative amount and the remark "Cheque returned unpaid - reversal" undoes the earlier receipt. Add the amount back to the same invoice.

**A6. Credit notes.** Reduce the invoice named in `against_invoice`. If it is blank, apply FIFO to the customer's oldest open invoices.

**A7. Write-offs.** Each row in `write_offs_apr2025_nov2026.csv` removes that amount from that invoice on the write-off date. Write-offs are approved at quarter-end for invoices more than 365 days past due.

**A8. Items posted outside the billing system.** Check the manual journals listed in `gl_control_nov2026.md`. Any debit to a customer that is not in the invoice file must be added to that customer's ledger as an open item, with a due date based on the customer's terms.

**A9. Unapplied credits.** Before ageing, set off any unapplied credit against the same customer's oldest open items. Show any credit still left as a negative figure. Do not age it.

**A10. The ledger must agree with the books.** Total of open items minus unapplied credits = trade receivables control balance in `gl_control_nov2026.md`.

## Part B: ageing

Age every open item by **days past due** at the ageing date:

| Bucket | Days past due |
| --- | --- |
| Not due | 0 or less |
| 1-30 | 1 to 30 |
| 31-60 | 31 to 60 |
| 61-90 | 61 to 90 |
| 91-120 | 91 to 120 |
| 121-150 | 121 to 150 |
| 151-180 | 151 to 180 |
| 181-210 | 181 to 210 |
| Over 210 | more than 210 |

## Part C: the loss allowance (expected credit loss, ECL)

**C1. Two parts.** Allowance = **specific provisions** for credit-impaired customers and disputed invoices + a **collective provision** for everything else (the "pool").

**C2. Specific provisions.** These come from the collection notes:

- A customer that is credit-impaired (for example, in insolvency proceedings): provide for its **whole balance × (1 − expected recovery)**. Take the whole customer out of the pool.
- A disputed invoice: provide for the **share management does not expect to collect**. Take that invoice's balance out of the pool. The customer's other invoices stay in the pool.

**C3. Roll rates.** Use the old system's month-end snapshots in `ageing_snapshots_may2025_oct2026.csv`. A roll rate is the share of a bucket's balance that is still unpaid one month later and has moved to the next bucket:

roll rate (bucket k) = balance in bucket k+1 at month-end t+1 ÷ balance in bucket k at month-end t

Calculate it for the seven 30-day steps from *Not due → 1-30* up to *151-180 → 181-210*. Use the **12 transitions from 31 Oct 2025 to 31 Oct 2026**, pooled: add up the twelve numerators, add up the twelve denominators, then divide. Do not average twelve monthly ratios. Single months are too noisy.

Check the snapshots before you use them. The file came from a system that was being retired.

**C4. Loss rates.** The loss rate for **181-210** and **Over 210** is **85%**. This comes from the write-off study done in March 2026; do not recompute it. Work backwards for the other buckets:

loss rate (bucket k) = roll rate (bucket k) × loss rate (bucket k+1)

**C5. Forward-looking adjustment.** Hotel and restaurant demand has been weak since mid-2026. Multiply every loss rate by **1.25 for the Hotel supply segment** (capped at 100%). Other segments use the loss rates unchanged.

**C6. Collective provision** = sum over pool balances of (balance in bucket × loss rate for its segment and bucket). Do not provide on unapplied credits.

**C7. Accounting entry.** The allowance at 31 October 2026 was calculated with the old method (below). Book only the change: if the new allowance is higher, debit *Impairment loss on trade receivables* and credit *Allowance for expected credit losses*. If it is lower, the entry is reversed.

**C8. The old method (for comparison only).** 25% of balances 91 to 180 days past due, plus 100% of balances more than 180 days past due, with no specific provisions and no pool.

## Part D: days sales outstanding (DSO)

DSO at a month-end = trade receivables at that month-end ÷ invoice sales of the last three calendar months (including that month) × number of days in those three months.

Use the old snapshots for June to October 2026 and your rebuilt ledger for November 2026.

## Worked example (made-up numbers, not from the data)

Suppose the pool has only two buckets that roll, and the snapshots say:

| Month-end | Not due | 1-30 | Over 30 |
| --- | --- | --- | --- |
| Month 1 | 1,000 | 200 | 50 |
| Month 2 | 1,100 | 250 | 70 |
| Month 3 | 900 | 330 | 90 |

Pooled roll rate *Not due → 1-30* = (250 + 330) ÷ (1,000 + 1,100) = 0.276. Pooled roll rate *1-30 → Over 30* = (70 + 90) ÷ (200 + 250) = 0.356. If the policy loss rate for *Over 30* is 85%, then loss rate (1-30) = 0.356 × 0.85 = 0.302, and loss rate (Not due) = 0.276 × 0.302 = 0.083. A balance of 500 in 1-30 needs a provision of 500 × 0.302 = 151.
