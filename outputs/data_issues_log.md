# Data Issues and Treatment Log

| # | File | Issue Found | Rows / Value Affected | Action Taken (Per Policy) |
| ---: | :--- | :--- | :--- | :--- |
| 1 | `ageing_snapshots_may2025_oct2026.csv` | Exact duplicate rows in **31 Mar 2026** snapshot (re-run after crash noted by IT) for C-031 to C-038 | **29 duplicate rows** (Rs 2,01,70,741 overstated) | Dropped exact duplicates before roll-rate & DSO calculations (3,168 → 3,139 rows). |
| 2 | `receipts_apr2025_nov2026.csv` | Non-canonical invoice references (lowercase, spaces, hyphens, missing leading zeros) | **16 receipt lines** | Normalized format (e.g., `phw / 25-26 / 01402` → `PHW/25-26/01402`) before matching. |
| 3 | `receipts_apr2025_nov2026.csv` | Receipt `RCT/25-26/00040` (5 Apr 2025, C-050) names `PHW/24-25/02104` (not in opening items or invoices) | **1 receipt line** (Rs 66,516) | Applied FIFO to payer C-050's oldest open invoices per Policy A4. |
| 4 | `receipts_apr2025_nov2026.csv` | Blank `applied_to_invoice` (remittance advice not received: C-005, C-021, C-036, C-050 etc.) | **132 receipt lines** | Applied FIFO to payer's oldest open invoices per Policy A4. |
| 5 | `receipts_apr2025_nov2026.csv` | Related-party payments (`C-061` paying `C-060`'s invoices under signed 2024 letter) | **76 receipt lines** (Rs 1,30,07,054) | Applied to the **named invoice of C-060**, not C-061's account, per Policy A4 & collection notes. |
| 6 | `receipts_apr2025_nov2026.csv` | Returned cheques (negative `amount_received`, 2 also with negative `tds_deducted`: −332, −257) | **4 reversal lines** | Re-debited invoice balance on reversal date per Policy A5 (all 4 later re-paid by NEFT). |
| 7 | `receipts_apr2025_nov2026.csv` | Over-settlement on named invoice (typically where an unallocated CN had already reduced it) | **90 receipt lines** | Capped invoice at zero and spilled excess FIFO to invoice customer's oldest open invoices per Policy A4. |
| 8 | `credit_notes_apr2025_nov2026.csv` | Blank `against_invoice` | **35 credit notes** | Applied FIFO to customer's oldest open invoices per Policy A6. |
| 9 | `sales_invoices_apr2025_nov2026.csv` | Festive scheme invoices (`scheme_code = DIWALI90`) | **142 invoices** (Sep–Oct 2025 & Sep–Oct 2026) | Overrode due date to **invoice date + 90 days** regardless of master terms (Policy A2). |
| 10 | `gl_control_nov2026.md` | Manual debit note `DN/26-27/014` (`JV/26-27/0412`, C-044, 12 Nov 2026) missing from billing export | **1 item** (Rs 1,18,000) | Added to C-044 ledger with 45-day due date (`2026-12-27`) per Policy A8. |
| 11 | `gl_control_nov2026.md` | Erroneous manual journal `JV/26-27/0419` reversed same day by `JV/26-27/0420` (C-023) | **2 lines** (Rs 2,40,000 Dr / Cr) | Net impact Rs 0; no ledger adjustment required. |
| 12 | `ageing_snapshots_may2025_oct2026.csv` | Occasional zero-denominator (`151-180` = 0 in Nov 2025, Feb 2026, May 2026) or >100% single-month roll rate (`91-120→121-150` = 102.0% in Dec→Jan 2026 due to rounding/timing) | 3 NaN + 1 >100% single-month ratio | Handled naturally by **pooling** numerators and denominators across all 12 transitions per Policy C3. |
