# Document 04: Bank Detail Rules

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-401: Invalid IBAN
Reason codes: invalid_iban
Policy: The IBAN on an invoice must pass the standard checks: the correct length for its country and a valid check-digit calculation. An IBAN that fails either check must not be used for payment.
Action: flag
Why: An invalid IBAN means a typing error or a deliberately altered account number. A reviewer must find out which, by contacting the vendor.

## Rule R-402: IBAN differs from the vendor record
Reason codes: iban_mismatch
Policy: If the IBAN on the invoice is valid but different from the IBAN in the vendor master list, the invoice is not paid and is sent to a reviewer. The reviewer contacts the vendor using the phone number in the master list, never a number or email address printed on the invoice.
Action: flag
Why: Changing the bank account on an invoice is a classic payment fraud. The invoice itself cannot be trusted to confirm its own account change.

## Rule R-403: Changing bank details
Reason codes: iban_mismatch
Policy: Vendor bank details change only through the vendor master change process, with a verified call-back and approval by a second person. An invoice, an email or a letter alone is never enough to change an account.
Action: flag
Why: Keeping the change process separate from invoice processing blocks most account-change fraud.
