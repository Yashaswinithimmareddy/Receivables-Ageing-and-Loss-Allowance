# Task 3: Receivables Ageing and Loss Allowance

Complete executed deliverable for **Peetalika Homeware Pvt Ltd** (Torodo Finance Task 3), covering **both**:
- The **5-customer `START-HERE.md` certificate deliverable** (live Excel `SUMIFS` formulas, ageing matrix, call-first decision, and 6-sentence polite reminder for C-014), and
- The **full 68-customer `README.md` project** (GL-reconciled ledger, 9-bucket ageing, data issues log, cleaned 12-month pooled roll rates, provision matrix, collective + specific ECL, November journal entry, sensitivity analysis, Jun–Nov DSO trend, Top 15 collections list, and CFO memo).

## Key Results Summary

- **30 Nov 2026 Net Trade Receivables (GL Match):** **Rs 21,21,03,970** (Difference: **Rs 0**)
- **30 Nov 2026 Total ECL Allowance (New Policy):** **Rs 1,13,16,934** (Collective: Rs 38,66,336 + Specific: Rs 74,50,598)
- **31 Oct 2026 Allowance (GL Trial Balance):** **Rs 50,17,199** (Exact recomputed match)
- **November 2026 Journal Entry:** **Dr Impairment loss / Cr Allowance Rs 62,99,735**
- **5-Customer Call First:** **`C-014` Mrinal Hospitality Supplies** (Rs 13,07,458 overdue across 9 invoices; Rs 1,25,963 >90 days late)
- **Full-Portfolio Top Legal Priority:** **`C-017` Indu Brass Emporium** (insolvency, Rs 78,20,130 balance, 90% specific provision)

## Folder Contents

- `source_data/` — Original 15 project files from `torodo-finance-task-3`
- `scripts/build_task3_project.py` — End-to-end reproducible Python script
- `outputs/`
  - `Task3_Receivables_Ageing_and_Loss_Allowance.xlsx` — Multi-tab Excel workbook with live `SUMIFS` formulas and embedded charts
  - `five_customers_ageing.csv`, `five_customers_invoices.csv`, `five_customers_report.md`, `customer_reminder_C014.md`
  - `ageing_30nov2026.csv`, `ageing_summary_bucket_segment.csv`, `control_reconciliation.md`, `data_issues_log.md`
  - `roll_rates.csv`, `roll_rates_chart.png`, `provision_matrix.csv`, `ecl_30nov2026.csv`, `journal_entry.md`
  - `dso.csv`, `dso_chart.png`, `collections_list.csv`, `memo.md`

## How to Rerun

```powershell
python scripts/build_task3_project.py
```

Requires Python 3 with `pandas`, `numpy`, `openpyxl`, and `matplotlib`.
