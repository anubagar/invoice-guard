# Document 01: Approval Limits and Escalation

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-101: Approval limit check
Reason codes: over_limit
Policy: Every vendor has an approval limit in the vendor master list. An invoice total at or below the limit may continue through automated checks. A total above the limit must not be approved automatically.
Action: flag
Why: Larger payments need a second pair of eyes, and the limit is the control that triggers it.

## Rule R-102: Escalation path for over-limit invoices
Reason codes: over_limit
Policy: An over-limit invoice is sent to a human reviewer with the invoice total, the vendor limit and the amount over the limit. The reviewer may approve it with a written note, reject it, or ask the vendor for clarification. The system never raises a vendor's limit by itself.
Action: flag
Why: Only an authorised person can accept a payment above the limit, and the decision must be recorded.

## Rule R-103: Split invoices
Reason codes: over_limit
Policy: A large charge must not be split into several smaller invoices to stay under the limit. Reviewers should look for several invoices from one vendor with consecutive numbers and near-identical dates.
Action: flag
Why: Splitting is a known way to avoid approval controls. This is manual guidance and is not detected automatically in this project.

## Rule R-104: When approval is allowed
Reason codes: clean
Policy: An invoice may be approved only when every check passes: the document shows no signs of tampering, the extracted fields match the document text, the vendor is known, the bank account matches the vendor record, the invoice number is new, the date is not in the future, and the total is within the limit.
Action: approve
Why: Approval is the outcome of passing every control, not the default. If any input is missing or uncertain, the invoice is flagged instead.
