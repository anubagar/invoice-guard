# Document 08: Audit and Record-Keeping

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-801: Every decision is recorded
Reason codes: clean, over_limit, duplicate_invoice, unknown_vendor, invalid_iban, iban_mismatch, tamper_suspected, future_date, extraction_mismatch, suspicious_text
Policy: Every decision (approve, flag or reject) is written to the audit log with the invoice identifier, the time, the tamper score, the result of each check, the rule cited and a plain-language explanation.
Action: informational
Why: An auditor must be able to see why any invoice was paid, held or refused.

## Rule R-802: Human confirmation and overrides
Reason codes: clean, tamper_suspected, over_limit
Policy: A person confirms every automated decision before it becomes final. If a person overrides the system, they record the new decision and a short reason, and both the original and the final decisions are kept.
Action: informational
Why: Keeping both decisions shows where people disagree with the system and who took responsibility.

## Rule R-803: Processing errors
Reason codes: processing_error
Policy: If the document cannot be read, a check cannot be run or a tool fails, the invoice is flagged for manual review with the reason recorded. A processing error never leads to approval.
Action: flag
Why: A control that fails silently is worse than no control. Uncertainty must always lead to a person.
