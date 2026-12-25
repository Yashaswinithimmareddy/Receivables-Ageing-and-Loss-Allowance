# Task 3: Receivables Ageing and Loss Allowance (Five-Customer Summary)

**Company:** Peetalika Homeware Pvt Ltd (fictional)  
**As-of Date:** 30 November 2026  
**Scope:** Invoices dated from **1 April 2026 onward** across 5 selected customers covering all 4 business segments, TDS and non-TDS accounts, and 30/45/90-day credit terms.

## Selected Customers

| Code | Customer Name | Segment | City | Terms | TDS | Invoices (Apr 26+) | Total Invoiced (Rs) | Paid incl. TDS (Rs) | Open (Rs) |
| :--- | :--- | :--- | :--- | ---: | :---: | ---: | ---: | ---: | ---: |
| C-014 | Mrinal Hospitality Supplies | Hotel supply | Bhopal | 45d | No | 35 | 63,88,448 | 35,27,465 | 28,60,983 |
| C-010 | Toral Home Centre LLP | Retail chain | Raipur | 90d | Yes | 41 | 1,85,39,995 | 95,51,740 | 89,88,255 |
| C-025 | Mahika Kitchenware Distributors | Distributor | Agra | 45d | Yes | 35 | 1,14,42,600 | 59,25,361 | 55,17,239 |
| C-045 | Saumya Digital Commerce | Online seller | Bhubaneswar | 30d | No | 46 | 17,46,870 | 9,43,124 | 8,03,746 |
| C-038 | Omkar Catering Equipment Co | Hotel supply | Kolkata | 45d | No | 17 | 25,49,847 | 15,62,788 | 9,87,059 |

*Total TDS deducted and credited as settled across matching receipts: **Rs 15,477**.*

## Ageing Summary by Customer (As at 30 November 2026)

| Code | Customer | Not due | 1 to 30 | 31 to 60 | 61 to 90 | More than 90 | Total Open | Total Overdue | % Overdue |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C-014 | Mrinal Hospitality Supplies | 15,53,525 | 7,32,632 | 2,97,672 | 1,51,191 | 1,25,963 | 28,60,983 | 13,07,458 | 45.7% |
| C-010 | Toral Home Centre LLP | 85,61,925 | 2,90,736 | 0 | 1,35,594 | 0 | 89,88,255 | 4,26,330 | 4.7% |
| C-025 | Mahika Kitchenware Distributors | 26,43,689 | 26,67,942 | 2,05,608 | 0 | 0 | 55,17,239 | 28,73,550 | 52.1% |
| C-045 | Saumya Digital Commerce | 1,52,138 | 4,25,305 | 2,26,303 | 0 | 0 | 8,03,746 | 6,51,608 | 81.1% |
| C-038 | Omkar Catering Equipment Co | 7,03,989 | 1,15,961 | 1,26,994 | 0 | 40,115 | 9,87,059 | 2,83,070 | 28.7% |
| **TOTAL** | **5 Customers** | **1,36,15,266** | **42,32,576** | **8,56,577** | **2,86,785** | **1,66,078** | **1,91,57,282** | **55,42,016** | **28.9%** |

## Who to Call First — and Why

**Call first: `C-014` — Mrinal Hospitality Supplies (Bhopal, Hotel supply, 45-day terms).**

- **Largest balance over 90 days late:** **Rs 1,25,963** (`PHW/26-27/00755`, due 25 Aug 2026 — **97 days late**).
- **Largest balance 61–90 days late:** **Rs 1,51,191** (`PHW/26-27/00813` = Rs 61,683 open after partial payment, 90 days late; `PHW/26-27/00874` = Rs 89,508, 82 days late).
- **Highest overdue share:** **Rs 13,07,458** (**45.7%** of its Rs 28,60,983 total open balance) is overdue across **9 invoices**, spanning every single overdue bucket.
- **Sector & qualitative risk:** Collection notes confirm Hotel supply demand is soft and **C-014 asked for longer payment terms** (declined). Early engagement prevents further slippage into 120–180+ days.

*(Note: In the full 68-customer ledger, `C-017` Indu Brass Emporium is in insolvency proceedings with Rs 78,20,130 overdue >90 days; it requires legal claim escalation and a 90% specific provision rather than a routine reminder call.)*

See [`customer_reminder_C014.md`](customer_reminder_C014.md) and the live-formula workbook `Task3_Receivables_Ageing_and_Loss_Allowance.xlsx` (`Summary_5Customers` tab).
