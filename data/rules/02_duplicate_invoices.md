# Document 02: Duplicate Invoice Policy

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-201: Duplicate invoice number
Reason codes: duplicate_invoice
Policy: If the same invoice number from the same vendor already exists in the payment ledger, the invoice is a duplicate and must not be paid again.
Action: reject
Why: Paying the same invoice twice is a direct financial loss and is easy to prevent with a ledger lookup.

## Rule R-202: Handling a rejected duplicate
Reason codes: duplicate_invoice
Policy: A rejected duplicate is logged with a reference to the original payment. The accounts payable team informs the vendor that the invoice was already paid. If the vendor claims the original payment failed, the team checks bank records before any new payment is made.
Action: reject
Why: A duplicate may be an honest resubmission or an attempt to be paid twice. Either way the original payment must be confirmed first.

## Rule R-203: Near-duplicates
Reason codes: duplicate_invoice
Policy: An invoice with a different number but the same vendor, amount and date as an earlier invoice deserves manual review.
Action: informational
Why: Fraudsters sometimes change the invoice number slightly. This is manual guidance and is not detected automatically in this project.
