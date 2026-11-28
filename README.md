# Invoice Guard

An AI pipeline that checks scanned invoices **before they are paid**. It looks for visual tampering with a CNN, reads the invoice with OCR and an LLM, checks the details against vendor, ledger and policy rules, and then **approves, flags for a person, or rejects**, with an explanation and an audit trail.

Capstone project, Certificate in Generative AI (IIT Bombay, June 2026 cohort). Author: *your name here*.

> **All data is synthetic.** No real invoices, vendors, bank accounts or customer data are used anywhere.

## The problem

Manual invoice checking is slow and inconsistent, and it is weakest where fraud hides. A changed amount, a pasted-over patch or a moved stamp is easy to miss, while the vendor list, bank account, approval limit and duplicate checks live in different places. A wrongly approved invoice is a real loss, so the system is built to be **safe first**: anything uncertain goes to a person.

## What it does

| Outcome | When |
|---|---|
| **Approve** | The image looks untouched and every check passes |
| **Flag for human review** | Suspected tampering, an IBAN that differs from the vendor record, an amount over the limit, a future date, hidden instructions in the text, a value that cannot be matched to the document, or any processing error |
| **Reject** | The vendor is unknown, or the invoice number was already paid |

![Architecture](docs/architecture.png)

## How it works

| Step | What happens | Technology | Problem it solves |
|---|---|---|---|
| 1 Read | The image becomes text | Tesseract OCR | The system needs the invoice text |
| 2 Extract | Six fields are read; each value must appear in the OCR text | Regular expressions or Gemini (JSON schema) | Reading varied layouts; stops an LLM inventing values |
| 3 Inspect | A CNN scores the totals block (stamp and total) for editing | TensorFlow / Keras CNN | Forgeries that pass every data check |
| 4 Check | Vendor known, not a duplicate, IBAN valid and matching, within limit, date not in the future, hidden instructions | MCP servers (ledger, IBAN validator) over SQLite | Fraud patterns that need records, not pixels |
| 5 Decide | reject > flag > approve; any missing input means flag | Plain Python (`agent/decision.py`) | Decisions that are predictable and cannot be steered by text |
| 6 Retrieve | Finds the policy rule to cite | Chroma vector database, all-MiniLM-L6-v2 embeddings (Hugging Face) | Consistent, auditable justification |
| 7 Explain | Plain-language explanation | Template, or Gemini | Analysts need to know why |
| 8 Record | Audit entry and an alert file; a person confirms or overrides | MCP ledger and notify servers | Accountability |

The agent is a **LangGraph** state machine. Every step is wrapped so that an error becomes a flag, never an approval.

## Course topics

| Topic | Where it is used |
|---|---|
| CNN | Tamper detector (Keras), trained from scratch on generated invoices |
| Transformers | Sentence-embedding transformer for retrieval; Gemini LLM for extraction and explanations. No transformer was fine-tuned |
| RAG | 8 policy documents (25 rules) in Chroma, cited in every decision |
| Agents | LangGraph workflow with tool use, state and fail-safe routing |
| MCP | Three servers: `ledger`, `iban-validator`, `notify` |
| LLM security | Prompt-injection defences and a 60-invoice injection test |

## Results

<!-- RESULTS:START -->
*Not filled in yet. Run `python eval/run_eval.py`, then `python eval/update_readme.py`.*
<!-- RESULTS:END -->

**CNN, validation set** (threshold 0.14, chosen so that at least 95% of forgeries are caught):

| Measure | Result |
|---|---|
| Forgeries caught (recall) | 96.3% (52 of 54) |
| Clean invoices wrongly flagged | 34.9% (23 of 66) |
| Precision | 69.3% |
| Pasted patches caught | 88.9% (the weakest type) |
| Accuracy at the default 0.5 cut-off, end of training | 92.5% |

The high false-alarm rate is the price of the safe threshold. See the limitations below.

## Screenshots

| | |
|---|---|
| ![Approve](docs/screenshots/01_result_approve.png) | ![Tamper flag](docs/screenshots/02_result_flag_tamper.png) |
| ![Duplicate reject](docs/screenshots/03_result_reject_duplicate.png) | ![Injection](docs/screenshots/04_injection.png) |
| ![Override](docs/screenshots/05_confirm_override.png) | ![Audit log](docs/screenshots/06_audit_log.png) |

## Setup (macOS)

```bash
brew install tesseract                      # OCR engine (a separate program)
python3 -m venv venv && source venv/bin/activate
python -m pip install -r requirements.txt   # TensorFlow is large; Python 3.10 to 3.12 is safest
export GEMINI_API_KEY="your-key"            # optional: only for the Gemini options
```

Always run Python tools as `python -m ...` inside the venv, so that the packages come from the venv.

## Run it

```bash
cd generator && python make_invoices.py && cd ..          # 1,200 synthetic invoices and labels
cd cnn && python prepare_crops.py && python train_cnn.py --epochs 15 && cd ..   # trains the CNN (about 15 min on a laptop CPU)
cd rag && python ingest.py && cd ..                       # builds the Chroma policy database

bash scripts/run_tests.sh                                 # all offline tests, one summary
cd agent && python run_samples.py --tools local --extractor rules --explain template && cd ..   # ten invoices end to end
python -m streamlit run app/streamlit_app.py              # the interface
cd eval && python injection_test.py && python run_eval.py && python update_readme.py   # evaluation
```

Variants: `--tools mcp` runs the tools over MCP; `--extractor llm+rules` and `--explain llm` use Gemini (the free tier allows only about 20 requests a day, and the system falls back to rules and templates automatically).

## Tests

`bash scripts/run_tests.sh` runs, in order: rule-document checker, database, IBAN and notify logic, decision engine (184,320 input combinations against an independent statement of the rules), suspicious-text detector, the whole pipeline with simulated failures, evaluation metrics, interface logic and an interface smoke test. Tests that need the CNN, Gemini or live MCP servers are run separately (`mcp_servers/test_all_servers.py`, `agent/run_samples.py`).

## Design decisions

- **The decision is code, not an AI model.** An LLM only reads text and writes explanations; it cannot approve anything.
- **Fail safe.** A crashed step, an empty OCR result, an unavailable tool, an unwritable audit log or a malformed score all lead to a flag.
- **Text in an invoice is data.** It is quoted to the LLM as data, instruction-like phrases are detected and reported, and every extracted value must appear in the OCR text.
- **Humans stay in control.** The analyst confirms or overrides; an override needs a reason; both decisions are stored.
- **Honest evaluation.** The test split is used once; the threshold was chosen on the validation split only.

## Limitations

- The tampering is produced by this project's own generator, so the CNN may have learned the generator's habits. Results describe a synthetic benchmark, not real-world fraud detection.
- The safe threshold flags about a third of clean invoices. A person reviews them, which costs time.
- OCR confuses look-alike characters (O and 0, I and l). That causes some false flags, and neither the LLM nor the cross-check can repair a misread.
- Test sets are small (about 120 invoices, 54 tampered), so each figure can move by several points.
- Only invoices in the generated layout family are supported. No signature checking, cheques or KYC forms.
- Gemini results come from small samples because of free-tier limits.

## Repository layout

```
generator/    synthetic invoices, tampering, vendor list
cnn/          crop preparation, training, threshold selection, prediction
extract/      OCR, rules and Gemini extraction, cross-check, extraction evaluation
rag/          rule checker, Chroma ingestion, retriever
mcp_servers/  SQLite ledger, IBAN validator, notify (MCP servers and their logic)
agent/        LangGraph pipeline, tools, decision engine, checks, explanations
app/          Streamlit interface
eval/         evaluation, injection test, metrics, README updater
data/rules/   the 8 policy documents
docs/         architecture diagram and screenshots
scripts/      run_tests.sh
```

## Data statement

All invoices, vendors, IBANs and ledger records are generated by scripts. IBAN check digits are valid but the accounts do not exist. No real documents or financial data are used.
