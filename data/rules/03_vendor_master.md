# Document 03: Vendor Master List Rules

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-301: Payments only to known vendors
Reason codes: unknown_vendor
Policy: An invoice may be paid only if the vendor name matches an entry in the vendor master list. An invoice from a vendor that is not in the list must not be paid.
Action: reject
Why: The master list is the record of vendors that were checked and approved. A payment to anyone else bypasses that check.

## Rule R-302: Onboarding a new vendor
Reason codes: unknown_vendor
Policy: A new vendor is added only through the procurement onboarding process, which checks company identity, bank details and the requester's authority. Accounts payable staff and automated systems must not add vendors in response to an invoice.
Action: reject
Why: Fake vendors are a common fraud route. Onboarding separates the decision to trust a vendor from the decision to pay an invoice.

## Rule R-303: Vendor name matching
Reason codes: unknown_vendor
Policy: The vendor name on the invoice must match the master list entry. Small differences in letter case or spacing are acceptable. A different company name, even a similar one, is treated as an unknown vendor.
Action: reject
Why: Look-alike names are used to imitate real suppliers.
