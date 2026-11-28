# Document 05: Document Tampering Indicators

Synthetic policy for the fictional company Northwind Treasury Ltd, written for the Invoice Guard project.

## Rule R-501: Tamper score above threshold
Reason codes: tamper_suspected
Policy: When the image analysis gives a tamper score at or above the agreed threshold, the invoice must be sent to a human reviewer, even if every other check passes.
Action: flag
Why: A forged amount or stamp can still pass every data check. The image check is the only control that looks at the document itself.

## Rule R-502: What tampering looks like
Reason codes: tamper_suspected
Policy: Reviewers look for an amount whose digits differ in size or alignment from the text around it, a pale rectangle where text has been covered, a block of content that does not belong in that area, and a stamp that is moved, repeated or out of position.
Action: flag
Why: These are the visible marks of the three edit types the system tests for: altered amounts, pasted patches and shifted stamps.

## Rule R-503: Handling a suspected forgery
Reason codes: tamper_suspected
Policy: The reviewer asks the vendor for the original invoice through a verified channel and compares it with the received copy. The invoice is not paid until the original is confirmed. A tamper score is evidence, not proof, so the reviewer records the final decision and the reason.
Action: flag
Why: The model can be wrong in both directions, and a person must make the final judgement.
