# Project 1: Autonomous Data & Reporting Agent
### Market Research & Technical Spec

---

## 1. Why This Project (Market Rationale)

**Back-office automation and customer support are the two largest AI agent use cases by volume today**, with back-office/data work close behind marketing-driven agent adoption. Since you've already built a customer-support-style chatbot (AvairaTech internship), a back-office/data-analysis agent fills a genuinely different niche on your resume rather than repeating the same use case.

**Evaluation and reliability now matter more than the agent itself.** A 2026 analysis of AI engineer job postings found that 56% mentioned AI evaluation, 50% mentioned AI agents, and only 26% required RAG specifically — meaning hiring managers are screening for "can you prove your agent works reliably," not just "can you build an agent." This is a big shift from a year ago.

**MCP (Model Context Protocol) has become the standard for tool integration in 2026.** It was donated to the Linux Foundation's Agentic AI Foundation in December 2025 and has crossed 97 million monthly SDK downloads. Every major AI lab (Anthropic, OpenAI, Google, Microsoft, Amazon) has adopted it. Recruiters and job descriptions increasingly list "MCP" as a named skill, not just "tool use."

**Reliability is now a hiring filter.** Surveys show most developers don't fully trust AI-generated output and don't always verify it before shipping — which is exactly why evals, guardrails, and observability are called out as part of the "basic AI developer hiring checklist" in 2026 guides.

---

## 2. Project Concept

An agent that connects to a dataset (CSV files or a SQL database) and autonomously:
- Answers natural-language questions about the data (text-to-SQL / schema-aware retrieval)
- Generates on-demand or scheduled summary reports
- Detects anomalies/outliers in the data and explains them in plain language
- Exposes all of the above as **MCP tools**, not hardcoded functions
- Is fully traced and evaluated — every agent decision logged, with a small test-suite scoring answer accuracy

This mirrors what real "agentic data analysis" products in 2026 are built around: monitoring data, detecting when something changed, investigating why, and delivering a finished explanation without a human needing to open a dashboard first.

---

## 3. Recommended Tech Stack

| Layer | Recommendation | Why |
|---|---|---|
| **Orchestration** | LangGraph | Standalone since v1.0 (no LangChain dependency required), the most widely adopted framework by download count, and the strongest fit for stateful, auditable, multi-step workflows like this one |
| **Tool integration** | Custom MCP server wrapping your DB/reporting functions | Direct, hands-on MCP exposure — the specific 2026 differentiator recruiters are now screening for, even if your usage is a simple, single custom server |
| **NL → SQL** | Schema-aware prompting + a "programmer" step that writes SQL and a lightweight "critic" step that checks it before execution | This "generate then self-check" pattern is the standard approach used in production text-to-SQL agents, and gives you a concrete talking point in interviews |
| **Analysis / anomaly detection** | Pandas + scikit-learn (Isolation Forest or simple Z-score/statistical thresholds) | Lightweight, explainable, no heavy infra needed |
| **Data storage** | SQLite or DuckDB for the demo dataset | Zero-infrastructure, easy to seed with a public dataset (sales, server logs, finance) |
| **Backend** | FastAPI | You already know this from DocuChat AI — reuse and extend |
| **Frontend** | Streamlit (fastest to ship) or React if you want to match your existing DocuChat AI stack | Streamlit is the faster path to a working demo; React is more resume-consistent |
| **Observability & evals** | Langfuse (self-hosted, free, MIT-licensed) | Free, open-source, and covers tracing + evaluation + cost analytics in one tool — ideal for a student project with no budget, and a named tool that shows up across 2026 "best observability tools" roundups |
| **Deployment** | Render or Railway free tier | Consistent with how you already deployed DocuChat AI |

---

## 4. Real-World Reference Points (for inspiration, not to copy)

A couple of open-source projects show what "done well" looks like for this category:
- **OpsIQ** — a self-improving billing-anomaly-detection agent built with FastAPI + Streamlit + DuckDB + SQLite, running multiple anomaly detectors and taking remediation actions with an audit trail.
- **Agentic Data Analyzer** — a LangGraph-based multi-agent CSV analysis platform with separate Data Quality, Summary, Anomaly Detection, and Insights agents, storing structured results in PostgreSQL and deployed with a separate React frontend and API backend.

Both validate that this is a real, current category — not a toy idea — and give you architecture patterns to study (not copy).

---

## 5. Suggested Build Milestones

1. Pick a dataset and seed a SQLite/DuckDB database (e.g., sales, server logs, or finance transactions)
2. Build the schema-aware NL → SQL engine (generate + self-check pattern)
3. Add the anomaly detection layer (Isolation Forest / statistical thresholds)
4. Wrap the above as MCP tools behind a simple MCP server
5. Build the LangGraph agent that orchestrates NL→SQL, anomaly detection, and report generation
6. Add Langfuse tracing, then write a 20–30 question eval set to score answer accuracy
7. Wrap it in FastAPI + a dashboard, deploy to Render/Railway

---

## 6. Resume Bullet Draft Ideas (for later, once built)

- Built an autonomous data-analysis agent using LangGraph, orchestrating text-to-SQL query generation, statistical anomaly detection, and automated report generation over structured datasets.
- Exposed agent capabilities as custom MCP (Model Context Protocol) tools, enabling standardized, framework-agnostic tool discovery and invocation.
- Implemented a self-check ("critic") step for generated SQL to catch syntax and logic errors before execution, reducing invalid query rates.
- Instrumented the full agent pipeline with Langfuse for tracing, latency/cost logging, and an automated evaluation suite scoring answer accuracy against a curated question set.
