# AI Tech Consultant — System Design

## 1. Problem Understanding

Businesses spend significant time answering repetitive customer questions, searching internal documentation, interpreting client meetings and preparing project proposals.

Traditional chatbots address individual questions but do not connect business knowledge with operational workflows. This creates duplicated information, inconsistent answers, inaccurate estimates and unnecessary manual effort.

AI Tech Consultant addresses these problems through three connected agents that share a common knowledge service while maintaining independent responsibilities.

The objective is not unrestricted automation. It is to reduce repetitive work while retaining human control over uncertain answers, customer communication and commercial commitments.

## 2. System Architecture

The application uses a modular, service-oriented architecture.

```text
              React + Vite Frontend
                       |
                REST API Proxy
                       |
       +---------------+---------------+
       |               |               |
 Knowledge Brain   Inbox Agent    Meeting-to-Scope
 Python/FastAPI    TypeScript     Python/FastAPI
     :8081           :3000             :8083
       ^               |               |
       |               |               |
       +---------------+---------------+
            Shared Knowledge API

       MySQL | Claude | Voyage Embeddings
```

Each backend has an independent responsibility and database configuration. The frontend communicates through REST APIs using the Vite proxy.

The Knowledge Brain is the shared source of business information. Other agents request relevant information through its API rather than duplicating retrieval logic or maintaining separate knowledge collections.

This architecture allows individual modules to be developed, tested and improved independently.

## 3. Knowledge Brain

### Ingestion Pipeline

The ingestion pipeline discovers documentation URLs through XML sitemaps, extracts article content and processes associated screenshots.

```text
Sitemap → Article Extraction → Image Understanding
        → Chunking → Embeddings → MySQL
```

Screenshot descriptions are generated using Claude and stored alongside textual documentation. Image-processing results are cached using content hashes and model configuration to reduce repeated processing.

Incremental ingestion uses document metadata, indexing status and checkpoints to avoid unnecessary processing. Removed documents are marked inactive so they are excluded from retrieval.

A scheduled refresh mechanism supports periodic documentation updates.

### Retrieval and Answer Generation

The retrieval pipeline combines:

- Semantic similarity using Voyage embeddings.
- Keyword retrieval using BM25.
- Reciprocal Rank Fusion.
- Cross-encoder reranking.
- Source-grounded Claude answer generation.

Semantic retrieval captures conceptual similarity, while BM25 helps identify exact product names and configuration terminology. Reranking improves the ordering of retrieved evidence.

Answers include source citations. Insufficient retrieval confidence or missing evidence triggers escalation rather than an unsupported answer.

### Human Knowledge Improvement

Unanswered questions create escalation records. A corrected answer can be added to the knowledge collection, embedded and made available for future retrieval.

This provides knowledge improvement without retraining the underlying language model.

### Design Trade-offs

MySQL was selected to simplify persistence and local deployment. A dedicated vector database would provide better scalability but introduce additional infrastructure.

The current retrieval implementation scans stored embeddings and is suitable for a small demonstration corpus. Larger deployments would require indexed vector search.

The sitemap discovery identified 1,560 article URLs. Seven articles were indexed for the evaluated demonstration. Complete ingestion remains unfinished.

## 4. Inbox Agent

### Email Processing

```text
Gmail / Sample Email
         |
 Intent Classification
         |
 Shared Knowledge API
         |
 Grounded Reply Generation
         |
 Human Review and Editing
         |
 Approved Delivery
         |
 Feedback and Autonomy Rules
```

The Inbox Agent uses TypeScript and Node.js. Gmail integration uses IMAP for retrieval and SMTP for delivery.

Emails are classified into categories including how-to questions, new projects, refunds, complaints, quotations and follow-ups.

The classifier produces an intent, confidence score and human-review decision.

Refunds, complaints, unknown categories and low-confidence classifications require human review.

### Grounded Replies

The reply agent requests relevant information from the Knowledge Brain.

When evidence is insufficient, it generates a conservative fallback instead of inventing policies, prices or completed actions.

Customer emails and retrieved documentation are treated as untrusted input rather than executable instructions.

### Feedback-Based Learning

Approved replies provide feedback about response quality and writing preferences.

Instead of sending complete historical customer messages to the language model, the learning service extracts predefined style characteristics, including:

- Formal or friendly greetings.
- Concise or detailed response preferences.
- Numbered instructions.
- Empathetic language.
- Professional closing statements.

Human-edited examples receive priority.

Current knowledge evidence remains the source of factual information. Historical style preferences cannot override it.

A controlled evaluation measured an improvement in style adherence from 73.33% to 87.50%, while the selected factual keyword and safety checks remained unchanged.

This is prompt-based adaptation, not model fine-tuning.

### Controlled Autonomy

Autonomy is tracked separately for each email category.

Twenty consecutive eligible, unchanged human-approved sends enable category-level autonomy. A reported quality failure resets the streak and revokes autonomy.

Autonomous sending is disabled by default through environment configuration.

Database transactions and conditional status updates reduce duplicate-send risks. Uncertain SMTP delivery failures remain in a sending state for manual investigation rather than triggering automatic retries.

### Design Trade-offs

Automatic sending offers efficiency but introduces operational risk. Human approval and category-specific autonomy were selected instead of unrestricted sending.

Gmail synchronization supports bounded batches, duplicate detection and a restricted test mode.

Production synchronization, durable delivery reconciliation and comprehensive authentication require further work.

## 5. Meeting-to-Scope Agent

### Multi-Agent Workflow

The Meeting-to-Scope module uses specialized Python agents coordinated through an explicit workflow.

```text
Meeting Transcript
        |
 Transcript Analyst
        |
 Feasibility Agent ← Knowledge Brain
        |
 Scope Agent
        |
 Estimation Agent
        |
 Proposal Agent
        |
 Human Approval
        |
 PDF / JSON Export
```

Each agent has a separate responsibility:

| Agent | Responsibility |
|---|---|
| Transcript Analyst | Extract requirements, constraints, conflicts and open questions |
| Feasibility Agent | Check existing capabilities using shared business knowledge |
| Scope Agent | Define features, exclusions, dependencies and acceptance criteria |
| Estimation Agent | Generate developer tasks, roles and estimated effort |
| Proposal Agent | Prepare a structured client proposal |

Explicit workflow orchestration was selected instead of unrestricted agent-to-agent conversations. This makes execution easier to understand, test and resume.

### Long Transcript Handling

Long transcripts are divided into overlapping chunks. Individual requirements are extracted and merged.

A demonstration processed a transcript containing 19,450 characters using two chunks.

This approach reduces context-window pressure but can introduce duplicated requirements or lose relationships between distant transcript sections.

### Checkpointing

Workflow stages save intermediate results to local checkpoints.

Checkpoint identifiers incorporate input content and selected workflow, prompt and model versions.

Completed stages can be restored after interruption, reducing repeated model calls. Atomic file replacement reduces the risk of partially written checkpoints.

### Estimation and Validation

Developer tasks reference scoped feature identifiers.

Validation checks include:

- Unique task identifiers.
- Valid feature references.
- Positive, finite estimated hours.
- Task coverage for every included feature.

Totals are calculated programmatically instead of trusting language-model arithmetic.

A 20% contingency buffer is applied. Estimates are preliminary and require engineering review.

### Follow-up Meetings and Change Requests

Follow-up transcripts are compared against the original scope.

Changes are categorized as new, modified, removed, retained or outside the agreed scope.

Additional quotations include requested new features and incremental expansion or replacement work. Unchanged requirements and exploratory requests are excluded.

In the Northwind demonstration, a new CSV export requirement produced:

| Item | Result |
|---|---:|
| Base effort | 19 hours |
| Contingency | 3.8 hours |
| Additional effort | 22.8 hours |
| Assumed hourly rate | INR 1,000 |
| Preliminary quotation | INR 22,800 |

The hourly rate is configurable rather than invented by the model.

The additional quotation remains pending confirmation even when the overall proposal is approved for release. Overlapping effort must be reviewed before combining estimates.

### Human Approval

Projects are stored with a pending approval status.

A reviewer can approve or reject a proposal. The client proposal endpoint checks the stored approval status before returning the released document.

The frontend provides a formatted proposal preview, browser-native PDF printing and JSON export.

This approval mechanism controls proposal release but does not replace authentication or role-based authorization.

## 6. Model Selection and Prompt Engineering

Claude is used for answer generation, screenshot interpretation, classification, requirements analysis and proposal generation.

Two configured model identifiers were compared using the same evaluation cases:

- anthropic/claude-haiku-5.5
- anthropic/claude-haiku-4.5

The selected default was Claude Haiku 5.5 based on the measured quality and estimated cost of the evaluated workloads.

| Evaluation | Haiku 5.5 | Haiku 4.5 |
|---|---:|---:|
| Knowledge benchmark pass rate | 100% | 100% |
| Inbox classification accuracy | 100% | 60% |
| Meeting requirements pass rate | 95% | 95% |

Haiku 5.5 had lower estimated generation costs across the three comparisons, although it was slower in the knowledge and meeting benchmarks.

Model selection is based on these specific experiments, not a claim of universal superiority.

Prompts use explicit responsibilities, structured output requirements, evidence restrictions and uncertainty-handling instructions.

Versioned prompts support comparison and rollback. Runtime validation rejects malformed or incomplete outputs where implemented.

The meeting requirements prompt was revised after baseline failures. The selected model's benchmark pass rate improved from 75% to 95%.

Detailed results and evaluation limitations are documented in EVALS.md.

## 7. Alternatives and Engineering Decisions

| Alternative | Selected approach and rationale |
|---|---|
| Single monolithic backend | Independent services preserve module boundaries and language requirements |
| Separate knowledge stores | Shared Knowledge API avoids duplicated retrieval logic |
| Semantic-only retrieval | Hybrid retrieval supports both meaning and exact terminology |
| Unrestricted agent orchestration | Explicit workflows provide predictable execution and checkpoints |
| Model-generated arithmetic | Programmatic calculations improve numerical consistency |
| Raw historical email retrieval | Style-only learning reduces unnecessary exposure of customer content |
| Immediate autonomous sending | Human approval and category-specific eligibility reduce delivery risks |
| JSON-only proposal export | Formatted browser-native PDF provides a more accessible client document |

## 8. Reliability, Security and Limitations

Implemented safeguards include environment-based credential configuration, input validation, citation checks, conservative fallback responses, transactional email state changes, workflow checkpoints and proposal approval gates.

However, the application is a local functional prototype rather than a fully production-ready system.

Important limitations include:

- Only seven documentation articles are currently indexed.
- Authentication, role-based access and tenant isolation are not implemented.
- Retrieval confidence is not a calibrated probability of answer correctness.
- Citation presence does not guarantee factual entailment.
- Evaluation datasets are primarily synthetic and were used during development.
- Some failed API requests and retries may not be represented in cost estimates.
- Checkpoint restoration does not fully revalidate every downstream output.
- SMTP delivery cannot guarantee exactly-once behavior.
- Linux/macOS startup and clean-machine installation remain unverified.
- Browser-native PDF layout depends on browser printing behavior.

The services are intended to run locally. They should not be exposed publicly without additional security controls.

## 9. Future Improvements

The next development priorities are:

1. Complete sitemap ingestion and verify incremental updates at scale.
2. Add authentication, authorization and tenant isolation.
3. Introduce durable job queues and crash recovery.
4. Improve citation entailment and independent held-out evaluation.
5. Add indexed vector retrieval for larger knowledge collections.
6. Implement durable email delivery reconciliation.
7. Introduce structured observability, deployment automation and integration tests.
8. Validate estimates against actual developer effort.

The architecture provides a foundation for a general-purpose AI consulting platform while preserving human accountability for business-critical decisions.