# General Ledger Control Reconciliation — 30 November 2026

Peetalika Homeware Pvt Ltd — Trade Receivables Control (Domestic Customers)

## 1. Control Account Roll-Forward (31 March 2025 → 30 November 2026)

| Line Item | Amount (Rs) | Source |
| :--- | ---: | :--- |
| Opening open items (31 Mar 2025) | 16,79,79,139 | `opening_open_items_31mar2025.csv` (733 items) |
| Add: Sales invoices (Apr 2025 – Nov 2026) | 1,22,65,39,597 | `sales_invoices_apr2025_nov2026.csv` (5,458 invoices) |
| Add: Manual debit note `DN/26-27/014` (`JV/26-27/0412`, C-044) | 1,18,000 | `gl_control_nov2026.md` (freight recoverable) |
| Less: Credit notes (Apr 2025 – Nov 2026) | (45,90,591) | `credit_notes_apr2025_nov2026.csv` (216 credit notes) |
| Less: Receipts + TDS net of cheque reversals | (1,17,29,71,518) | `receipts_apr2025_nov2026.csv` (5,591 lines) |
| Less: Approved write-offs (Apr 2025 – Nov 2026) | (49,70,657) | `write_offs_apr2025_nov2026.csv` (46 write-offs) |
| **Rebuilt Sub-Ledger Total (Gross Open Items)** | **21,21,03,970** | `ageing_30nov2026.csv` |
| Less: Unapplied credits after Policy A9 set-off | (0) | Policy A9 |
| **Rebuilt Net Trade Receivables** | **21,21,03,970** | |
| **GL Control Account Balance (30 Nov 2026)** | **21,21,03,970** | `gl_control_nov2026.md` |
| **Unexplained Difference** | **0** | **Exact match** |

## 2. Manual Journals in November 2026 (`gl_control_nov2026.md`)

- **`JV/26-27/0412` (12 Nov 2026, C-044, Rs 1,18,000 Dr):** Debit note `DN/26-27/014` for freight recoverable (outside billing export). **Added** to C-044's ledger as an open item due **27 Dec 2026** (45-day terms, `Not due`).
- **`JV/26-27/0419` & `JV/26-27/0420` (17 Nov 2026, C-023, Rs 2,40,000 Dr / Cr):** Misposting and same-day reversal. **Net impact: Rs 0**.

## 3. Cross-Check Against Legacy System (31 Oct 2026)

- Old-method allowance recomputed from 31 Oct 2026 snapshot = **Rs 50,17,199** vs GL trial balance **Rs 50,17,199 Cr** (difference: **Rs 0**).
- 31 Oct 2026 snapshot `151-180` bucket = **Rs 10,36,825** vs rebuilt 30 Nov 2026 `181-210` bucket = **Rs 10,36,825** (exact rupee match).
- Zero negative open items, zero items exceeding original invoice amount, and zero unapplied credits remaining after A9 set-off.

## 4. Sample Auditor Trace — C-044 Megh Utensil Agencies

| Item | Invoice Date | Due Date | Days Late | Bucket | Orig Amount (Rs) | Open Balance (Rs) |
| :--- | :--- | :--- | ---: | :--- | ---: | ---: |
| PHW/26-27/01622 | 2026-10-11 | 2026-11-25 | 5 | 1-30 | 4,06,880 | 4,06,880 |
| DN/26-27/014 | 2026-11-12 | 2026-12-27 | -27 | Not due | 1,18,000 | 1,18,000 |
| PHW/26-27/02059 | 2026-11-19 | 2027-01-03 | -34 | Not due | 1,85,343 | 1,85,343 |
| PHW/26-27/02075 | 2026-11-20 | 2027-01-04 | -35 | Not due | 2,20,460 | 2,20,460 |
| PHW/26-27/02086 | 2026-11-21 | 2027-01-05 | -36 | Not due | 2,45,159 | 2,45,159 |
| **Total C-044** | | | | | | **11,75,842** |
