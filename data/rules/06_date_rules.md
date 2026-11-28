# Document 06: Invoice Date Rules

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-601: Invoice date in the future
Reason codes: future_date
Policy: An invoice dated after the processing date must not be approved automatically. It is sent to a reviewer to check for a date typing error or an invoice issued before the goods or services were delivered.
Action: flag
Why: A future date is a sign of a mistake, advance billing or a falsified document.

## Rule R-602: Payment terms
Reason codes: clean, future_date
Policy: The standard payment term is 30 days net from the invoice date. Payment is scheduled for the due date, not earlier, unless a vendor agreement allows early payment.
Action: informational
Why: This explains when approved invoices are paid. It does not change the decision.

## Rule R-603: Date format and extraction
Reason codes: future_date, extraction_mismatch
Policy: Dates are read from the invoice as year-month-day. If the extracted date cannot be found in the document text, the extraction is treated as unreliable and the invoice is flagged.
Action: flag
Why: A date read incorrectly can hide a future date or make an old invoice look current.
