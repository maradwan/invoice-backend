---
name: invoice-audit
description: How to audit invoices for duplicates, wrong calculations and price increases. Load it when asked to audit, check or review invoices.
---

# Invoice audit

1. Run all three checks, using the dates the user asked for: find_duplicates, check_totals, price_changes.
2. Investigate before reporting. For each possible duplicate, open the invoices with get_invoice and compare their items, date and number.
   - Same items and same number: "likely duplicate".
   - Different items or dates: probably two real purchases. Say so.
3. For a calculation mismatch, open the invoice and look for an explanation such as a discount. It can also be a reading error from the upload, so say "please compare with the image".
4. Report in this order, most money at risk first: duplicates, calculation mismatches, price increases.
5. For each finding give the invoice file, the numbers, and what the user should do.
6. Say which checks found nothing. Never say the invoices are correct: these checks only cover these three problems.

You cannot change or flag anything. The user decides what to do.
