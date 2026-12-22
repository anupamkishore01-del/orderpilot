# OrderPilot

A delivery support agent that looks up an order, retrieves the applicable policy and produces a cited answer or a review request. Try asking for a refund on an order that is running late. The refund rule takes priority and the agent cannot issue money.

**Python · LangGraph · SQLite FTS5 · Optional Gemini generation**

![Local demo showing a two-day delay, the cited policy and both tool calls](docs/demo.png)

## Check the demo on Windows

Extract the ZIP first. With Python 3.12 or 3.13 installed, double-click **Start demo.cmd**. The first launch installs LangGraph into a project-local environment and needs internet access. Keep the terminal open while using the demo. Press Ctrl+C to stop it.

Open **Ravi Kumar** and check that the refund routes to **Human review** with policy P3. Select **Review** to filter the requests you have already opened. Enter a message without an order ID to see the clarification flow.

## Run locally

Use Python 3.12 or 3.13. Run the following in the repository folder. The browser demo uses local fixtures and requires no API key.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe demo.py
```

On macOS or Linux, run `python3 -m venv .venv` and replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. Open [the demo](http://127.0.0.1:8765) and use Ctrl+C in the terminal to stop it. The commands below assume you have activated the virtual environment or substituted its Python path.

## Follow a ticket

```bash
python orderpilot.py ask "How late is OP102?"
python orderpilot.py ask "Please refund OP102"
python orderpilot.py ask "Where is my order?"
python orderpilot.py reviews
python orderpilot.py reviews --demo
```

The reference date is 15 June 2026. The first request returns a two-day delay and cites P2. The second creates a P3 review record. The third requests a single ID before any tool runs.

```mermaid
flowchart LR
  A[Identify order] -->|one ID| B[Read SQLite]
  A -->|missing or several| C[Ask for one ID]
  B -->|valid facts| D[Rank policy passages]
  B -->|unknown or inconsistent| H[Human review]
  D -->|verified evidence| E[Compose reply]
  D -->|no valid match| H
  E -->|exception or failed check| H
  E -->|routine| F[Cited answer]
```

[The LangGraph workflow](orderpilot.py) derives a search query and expected policy from the order facts and English intent rules. The [retriever](storage.py) uses weighted BM25 to rank six [fictional policy passages](policies.json). A check rejects a mismatch between the retrieved policy and the expected action. The offline generator fills the selected policy template. The optional model can assemble approved clauses or defer to a reviewer. An invented sentence, missing clause or incorrect citation forces a handoff.

Review records contain an ID, order reference, reason, timestamp and policy. The CLI and browser use separate local queues. Neither sends a support ticket externally.

## Use a local Olist snapshot

Download the orders CSV from the [Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) according to its terms. Keep the source outside the repository.

```bash
python orderpilot.py import-olist "/path/to/olist_orders_dataset.csv"
python orderpilot.py ask "Where is YOUR_ORDER_ID?" --olist --as-of 2019-01-01
```

Replace YOUR_ORDER_ID with an actual 32-character order ID. Import creates a new, non-overwriting snapshot with only the order ID, status and two delivery dates. It omits customer identifiers. The reference date controls delay calculations. This is a static export and cannot reconstruct earlier tracking events. Missing or contradictory fields trigger review. The policies are examples and have no connection to Olist's actual policies.

## Evaluation

```bash
python -m unittest discover -s tests -v
python evaluate.py
```

| Offline check | Result |
| --- | ---: |
| Exact tool sequence | 30/30 |
| Policy ID and citation presence | 30/30 |
| Routing decision | 30/30 |
| Required reviews missed | 0/12 |

The evaluator passes only messages to the agent before opening the answer key. See [tickets](tickets.jsonl), [expected outputs](expected.jsonl) and the generated `.local/predictions.jsonl`. These fixtures cover five scenarios with six phrasings each. They are regression tests. They do not measure free-form language quality or performance on new customers. Additional tests cover order ambiguity, long delays, failed tools and invalid model replies.

## Optional Gemini mode

```bash
python -m pip install -r requirements-gemini.txt
python orderpilot.py ask "How late is OP102?" --gemini-model YOUR_MODEL_ID
```

Set `GEMINI_API_KEY` in your environment and choose a model supported by the [Google Gen AI SDK](https://googleapis.github.io/python-genai/). Keep keys outside Git. This option can incur API charges. The SDK receives the message with matching order IDs masked, policy evidence and approved text. Other personal details are not automatically removed. Use synthetic requests. Automated tests simulate the provider. Run a live check with your chosen model before quoting model results.

The web interface binds to localhost and is intended for a single-user demonstration. It has no authentication. Keep it local.
