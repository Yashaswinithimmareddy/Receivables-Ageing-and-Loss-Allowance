# Start here: Task 3, Receivables Ageing and Loss Allowance

This is all you need for your certificate. `README.md` describes the full project. It is optional, for those who want to do more.

## Steps

1. **Understand the question.** Customers buy now and pay later. Who still owes money, and for how long? Open customers.csv and choose five customers.
2. **Find what was sold.** Take their invoices from sales_invoices_apr2025_nov2026.csv, only from April 2026 on. Due date = invoice date + credit_terms_days.
3. **Find what was paid.** receipts_apr2025_nov2026.csv says which payment belongs to which invoice. Paid = amount_received + tds_deducted. SUMIFS helps.
4. **Work out what is open.** Open = invoice minus paid. How many days late is each one on 30 November 2026?
5. **Make groups.** Not due, 1 to 30, 31 to 60, 61 to 90, and more than 90 days late. Add up each group for each customer.
6. **Decide whom to call.** Which customer would you call first, and why? Write a polite reminder in 5 to 8 sentences.

## What you submit

- One public link to your sheet for the five customers and your reminder

Write this title at the top of your work: **Task 3: Receivables Ageing and Loss Allowance**

Paste one link that opens without signing in into Task 3 on your Torodo dashboard. More links go into the note for your reviewer.

## What your reviewer looks for

- The due dates and the days late are right.
- The groups add up to the open amount of each customer.
- The reminder is polite and has the right numbers.
