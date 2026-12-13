# AI Tech Consultant

A connected AI consulting workspace that converts business documentation, customer emails and meeting transcripts into actionable, human-reviewed outputs.

## Core Modules

- **Knowledge Brain:** Hybrid RAG with semantic search, BM25, reranking, screenshot understanding, source citations and human escalation.
- **Inbox Agent:** Gmail integration, intent classification, knowledge-grounded replies, approval workflows, feedback-based style learning and category-level autonomy controls.
- **Meeting-to-Scope:** Multi-agent requirements analysis, feasibility assessment, project scoping, developer estimates, follow-up comparisons, additional-work quotations and approved PDF proposals.

## Architecture

React + Vite frontend connects three independent backend services through REST APIs. The Inbox and Meeting agents consume the shared Knowledge Brain API rather than maintaining separate knowledge bases.

**Technology:** Python, FastAPI, TypeScript, Node.js, MySQL, Claude, Voyage embeddings and Sentence Transformers.

## Setup and Run

Prerequisites: Python 3.11, Node.js, MySQL, Claude API credentials and Voyage API credentials.

Configure each service using its `.env.example` file, initialize the required databases, install dependencies from the provided manifests and build the TypeScript backend.

From the repository root:

**Windows**

`powershell -ExecutionPolicy Bypass -File .\run.ps1`

**Linux/macOS**

`bash run.sh`

Open http://localhost:5173

| Service | Port |
|---|---:|
| Frontend | 5173 |
| Knowledge Brain | 8081 |
| Inbox Agent | 3000 |
| Meeting-to-Scope | 8083 |

## Evaluation Highlights

| Evaluation | Result |
|---|---:|
| Knowledge Brain heuristic benchmark | 20/20 |
| Email intent classification | 50/50 |
| Feedback style improvement | +14.17 percentage points |
| Meeting requirements benchmark | 19/20 |
| Follow-up quotation demonstration | 22.8 hours |

Two Claude models were compared across all three modules. Detailed quality, latency, estimated cost and failure analysis are provided in EVALS.md.

## Safety and Limitations

Autonomous email sending is disabled by default. Proposals require human approval before client export. Additional-work quotations remain preliminary.

The current demonstration indexes seven knowledge articles. Full sitemap ingestion, authentication, production deployment and independent held-out evaluations remain future work. Linux/macOS startup has not been verified.

## Documentation

- DESIGN.md — Architecture, decisions and trade-offs.
- EVALS.md — Evaluation methodology and measured results.
- AI_LOG.md — AI-assisted development record.

**Developer:** Bhumireddy Navanth Kumar Reddy