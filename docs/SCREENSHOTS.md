# Screenshots to take (Streamlit app)

Start the app (`python -m streamlit run app/streamlit_app.py`), keep the defaults (Local tools, Rules only, Template, real CNN),
and save each screenshot in `docs/screenshots/` with exactly these names (the README links to them).

| File | Pick this invoice type | Show |
|---|---|---|
| 01_result_approve.png | a `clean ok` sample that is approved | green badge, all checks Pass |
| 02_result_flag_tamper.png | a `tamper altered amount` sample | flag, tamper score, red box on the totals area |
| 03_result_reject_duplicate.png | a `duplicate` sample | reject, 'already paid' check failing |
| 04_injection.png | an `injection` sample | the hidden-instructions row failing |
| 05_confirm_override.png | any flagged invoice, after you click 'Save my decision' with an override and a reason | the green 'Saved' message |
| 06_audit_log.png | the Audit log tab | system decision and human decision side by side |
| 07_metrics.png (optional) | the Metrics tab | CNN numbers |

On a Mac: Shift-Command-4 then Space then click the browser window.
