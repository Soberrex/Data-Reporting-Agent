# Autonomous Enterprise Data & Reporting Agent

> A production-grade analytical AI agent orchestrating schema-aware DuckDB query generation, deterministic AST safety guardrails, statistical anomaly detection, and automated executive reporting.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![DuckDB](https://img.shields.io/badge/DuckDB-OLAP%20Engine-yellow.svg)](https://duckdb.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-State%20Machine-orange.svg)](https://www.langchain.com/langgraph)
[![sqlglot](https://img.shields.io/badge/sqlglot-AST%20Guardrails-green.svg)](https://github.com/tobymao/sqlglot)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)

---

## 📌 Architecture Overview

This project implements an enterprise-grade agentic architecture for business intelligence and data reporting. Unlike basic Text-to-SQL wrappers, this agent is built around **stateful self-healing execution loops**, **deterministic security guardrails**, and **in-process columnar analytics**.

```
                           [ User Business Question ]
                                       │
                                       ▼
                     ┌──────────────────────────────────┐
                     │         1. Semantic Router       │
                     │  (Direct Query vs Anomaly vs WS) │
                     └─────────────────┬────────────────┘
                                       │
                                       ▼
                     ┌──────────────────────────────────┐
                     │    2. Dynamic Schema Retriever   │
                     │  (schema_catalog.json & glossary)│
                     └─────────────────┬────────────────┘
                                       │
                                       ▼
                     ┌──────────────────────────────────┐
        ┌───────────►│       3. SQL Generator Node      │
        │            │   (Few-Shot DuckDB SQL Builder)  │
        │            └─────────────────┬────────────────┘
        │                              │
[Self-Healing Loop]                    ▼
        │            ┌──────────────────────────────────┐
        │            │      4. AST Guardrail & Critic   │
        │            │    (sqlglot parse & validation)  │
        │            └─────────────────┬────────────────┘
        │                              │
        │                  Valid & Safe SELECT?
        │                     ├── NO ──► Rejection / Self-Correction
        │                     └── YES
        │                              ▼
        │            ┌──────────────────────────────────┐
        │            │      5. DuckDB Engine (OLAP)     │
        │            │    (Read-only in-process query)  │
        │            └─────────────────┬────────────────┘
        │                              │
        │                     Execution Success?
        └── Failure (Retry < 2) ───────┴──► Success
                                           │
                                           ▼
                     ┌──────────────────────────────────┐
                     │  6. Anomaly & Synthesis Engine   │
                     │ (Isolation Forest, Z-score, JSON)│
                     └─────────────────┬────────────────┘
                                       │
                                       ▼
                     ┌──────────────────────────────────┐
                     │    7. Executive Presentation     │
                     │   (Plotly Spec, Summary, Audit)  │
                     └──────────────────────────────────┘
```

---

## 🌟 Key Features

1. **Stateful LangGraph Orchestration with Self-Healing:**
   - Coordinates multi-step reasoning: intent classification, schema injection, query generation, AST safety checks, and synthesis.
   - Built-in **Critic feedback loop**: If DuckDB throws a syntax or schema error, the error trace is passed back to the generator to self-correct automatically (up to 2 retries).

2. **Deterministic AST SQL Guardrails (`sqlglot`):**
   - Pure Python Abstract Syntax Tree (AST) validation runs *outside* the LLM.
   - Strictly enforces read-only `SELECT` statements; permanently blocks destructive operations (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`, `PRAGMA`).
   - Automatically injects `LIMIT 1000` to prevent unbounded memory consumption.

3. **In-Process Columnar OLAP with DuckDB:**
   - Leverages DuckDB for vectorized query execution (typically 60-150ms on the seeded dataset) without external database servers or cloud hosting costs.

4. **Statistical Anomaly & Outlier Engine:**
   - Integrates `scikit-learn` (Isolation Forest) and rolling Z-score statistical tests to identify temporal outliers and margin dips automatically.

5. **Semantic Schema Catalog & Business Ontology:**
   - Decoupled `schema_catalog.json` maps human business terminology (e.g., MRR, Gross Margin, Churn) to physical database tables, preventing schema hallucinations.

---

## 🗂️ Project Structure

```
.
├── data/
│   ├── schema_catalog.json        # Semantic metadata dictionary & table relationships
│   └── seed_data.py               # Generates synthetic multi-table SaaS dataset
├── src/
│   ├── agent/
│   │   ├── nodes/
│   │   │   ├── router.py          # Intent classification node
│   │   │   ├── schema_retriever.py# Dynamic schema context selection
│   │   │   ├── sql_generator.py   # Schema-aware SQL generation
│   │   │   ├── critic.py          # AST validation & self-healing execution
│   │   │   └── synthesizer.py     # Executive briefing & Plotly chart builder
│   │   ├── llm_client.py          # Multi-provider client (OpenAI, Groq, offline fallback)
│   │   ├── state.py               # TypedDict defining AgentState schema
│   │   └── graph.py               # Compiled LangGraph workflow
│   ├── guardrails/
│   │   └── ast_validator.py       # sqlglot-based read-only security enforcement
│   └── tools/
│       ├── db_tools.py            # DuckDB read-only connection manager
│       └── anomaly_tools.py       # Statistical Z-Score & Isolation Forest detectors
├── tests/
│   └── test_ast_guardrails.py     # Unit test suite for AST security guardrails
├── .env.example                   # Environment configuration template
├── .gitignore                     # Git ignore rules
├── requirements.txt               # Project Python dependencies
└── README.md
```

---

## 🚀 Quickstart

### 1. Clone & Set Up Environment

```bash
git clone https://github.com/Soberrex/Data-Reporting-Agent.git
cd Data-Reporting-Agent

# Using Conda
conda create -n ai_dev python=3.11 -y
conda activate ai_dev

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```bash
cp .env.example .env
# Edit .env and configure OPENAI_API_KEY or GROQ_API_KEY
```

### 3. Seed Database

Generate the synthetic enterprise SaaS dataset (organizations, users, subscriptions, invoices, support tickets):

```bash
python data/seed_data.py
```

### 4. Run Unit Tests

```bash
python tests/test_ast_guardrails.py     # AST guardrails
python tests/test_schema_retriever.py   # table selection and join closure
python tests/test_synthesizer.py        # chart spec and anomaly triggering
python tests/test_api.py                # API endpoints (needs the seeded DB)
```

### 5. Run the Dashboard

```bash
python -m uvicorn src.api.main:app --reload
```

Open <http://127.0.0.1:8000>. Ask a question or pick a preset and the
pipeline streams in stage by stage, with the chart, result table,
generated SQL and audit trail filling in as the run completes. The
guardrail probe at the bottom parses any SQL you paste and reports the
verdict without executing it.

### 6. Run the Terminal Demo

```bash
python demo.py            # interactive preset menu
python demo.py 1          # run a preset directly
python demo.py "..."      # ad-hoc question
```

---

## 🛡️ Security & Guardrails

| Threat | Guardrail Implementation |
| :--- | :--- |
| **SQL Injection / Mutation** | AST parsing via `sqlglot` strictly restricts syntax to `exp.Select` and `exp.Union`. |
| **Data Alteration** | DuckDB connection initiated with `read_only=True` at the driver level. |
| **Denial of Service (DoS)** | Unbounded queries are automatically rewritten with `LIMIT 1000`. |
| **Hallucinated Dialect** | Output transpiles directly to native DuckDB dialect expressions. |

---

## 🗺️ Roadmap

- [x] Phase 1: DuckDB multi-table SaaS dataset with injected anomalies & semantic schema catalog.
- [x] Phase 2: Deterministic AST guardrails and unit test suite.
- [x] Phase 3: LangGraph state machine with self-healing critic loop.
- [x] Phase 4: FastAPI service with Server-Sent Events (SSE) streaming.
- [x] Phase 5: Web dashboard with interactive Plotly visualizations and live pipeline tracing.
- [ ] Phase 6: Model Context Protocol (MCP) server integration for Claude Desktop / Cursor.
- [ ] Phase 7: Automated 50-query golden evaluation harness (Langfuse tracking).

---

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.
