# AI-Assisted Development Log

## AI Tool Usage

ChatGPT was used for AI-assisted architecture planning, code generation, debugging, prompt engineering, evaluation design and documentation. Cursor was used as a code editor.

Claude was used as the application's runtime language model through API integration.

## Five Useful Development Prompts

The following are summarized development prompts rather than verbatim conversation transcripts.

| Prompt objective | Outcome |
|---|---|
| Design three independent agents connected through a shared Knowledge Brain API. | Established modular architecture and independent backend services. |
| Implement hybrid retrieval with semantic search, BM25, reranking and citations. | Improved retrieval ordering and introduced evidence-grounded answers. |
| Implement safe email approval, feedback learning and category-level autonomy after 20 consecutive unchanged approvals. | Introduced transactional state changes, human oversight and controlled automation. |
| Compare two Claude models using identical evaluation cases, recording quality, latency, token usage and estimated cost. | Selected the lower-cost model configuration based on measured results. |
| Compare follow-up meeting requirements against the original scope and estimate only additional work. | Implemented structured scope comparison and preliminary change-request quotations. |

## Rejected AI Suggestion

An earlier estimation prompt instructed the model to exclude pending features. This conflicted with the requirement to estimate newly requested features before commercial approval.

The resulting additional-work estimation failed.

The prompt was revised to distinguish preliminary estimation from approval. Feature coverage and estimated hours were validated programmatically.

The subsequent workflow successfully generated six additional tasks, totaling 22.8 hours including contingency.

## Verification Approach

Generated implementations were reviewed through local execution, automated tests, database inspection, API testing and frontend demonstrations.

Prompt revisions were evaluated using recorded benchmarks rather than relying solely on AI-generated explanations.

Known failures and incomplete requirements are documented in DESIGN.md and EVALS.md.

## Conversation Records

The development conversation history is provided separately as supporting evidence of AI-assisted implementation, debugging and iterative improvement.