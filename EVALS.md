# AI Tech Consultant — Evaluation Report

## 1. Evaluation Methodology

Two Claude model configurations were compared across all three modules:

- Model A: anthropic/claude-haiku-5.5
- Model B: anthropic/claude-haiku-4.5

Each final model comparison used 20 cases per model under comparable task-specific conditions.

Evaluation dimensions included task correctness, output reliability, latency, estimated API cost and safety-related behavior.

Costs were calculated using reported token consumption and configured provider pricing. Failed requests, retries and infrastructure expenses may not be fully represented.

## 2. Knowledge Brain

### Evaluation Setup

The demonstration knowledge base contained seven documentation articles and 59 indexed chunks, including textual content and screenshot descriptions.

The benchmark contained 18 answerable questions and two unsupported questions.

Both models received the same retrieved evidence. Evaluation checked expected keyword coverage, citation presence and appropriate escalation.

### Model Comparison

| Metric | Haiku 5.5 | Haiku 4.5 |
|---|---:|---:|
| Evaluation cases | 20 | 20 |
| Passed cases | 20 | 20 |
| Heuristic pass rate | 100% | 100% |
| Successful generations | 18/18 | 18/18 |
| Correct unsupported escalations | 2/2 | 2/2 |
| Mean generation latency | 3.46 s | 2.29 s |
| P95 generation latency | 5.56 s | 3.50 s |
| Input tokens | 85,488 | 59,396 |
| Output tokens | 7,535 | 1,599 |
| Estimated generation cost | INR 1.1971 | INR 6.5490 |

Combined estimated generation cost: INR 7.7461.

Shared mean retrieval latency was approximately 5.11 seconds.

**Decision:** Haiku 5.5 achieved the same measured pass rate at approximately 81.7% lower generation cost, with an additional 1.16 seconds of mean generation latency.

### Retrieval Improvement

A small three-question retrieval experiment compared semantic search, hybrid retrieval and reranking.

Mean Reciprocal Rank improved from 0.8333 to 1.0000 after reranking. Recall@5 remained 1.0000.

The sample is too small to establish general retrieval superiority.

### Reliability

The Knowledge Brain test suite recorded 32 passing tests.

Unsupported questions triggered escalation instead of unsupported answers.

**Limitation:** Keyword coverage and citation presence are proxies, not independent factual accuracy or citation entailment measurements. Only seven of 1,560 discovered articles were indexed.

Evidence: task1-knowledge-brain/evaluation/

## 3. Inbox Agent

### Intent Classification

A dataset of 50 synthetic customer emails covered how-to questions, new projects, refunds, complaints, quotations, follow-ups and other requests.

The final classifier achieved 50/50 correct classifications on the development dataset, with approximately 1.62 seconds mean latency.

### Model Comparison

| Metric | Haiku 5.5 | Haiku 4.5 |
|---|---:|---:|
| Attempted cases | 20 | 20 |
| Correct classifications | 20 | 12 |
| Overall accuracy | 100% | 60% |
| Successful responses | 20 | 15 |
| Output reliability | 100% | 75% |
| Mandatory review cases passed | 6/6 | 3/6 |
| Mean successful latency | 1.38 s | 1.33 s |
| P95 latency | 1.96 s | 1.80 s |
| Estimated cost | INR 0.2328 | INR 0.8593 |
| Cost per valid response | INR 0.0116 | INR 0.0573 |

Combined recorded cost: INR 1.0920, excluding unknown usage from failed requests.

Haiku 4.5 produced five failed responses. Failed cases were retained in the accuracy denominator rather than excluded.

**Decision:** Haiku 5.5 achieved 40 percentage points higher overall accuracy and approximately 79.7% lower estimated cost per valid response.

### Feedback Learning Evaluation

Twenty synthetic scenarios were evaluated before and after enabling style-based learning, producing 40 model calls.

| Metric | Before | After |
|---|---:|---:|
| Style adherence | 73.33% | 87.50% |
| Factual keyword coverage | 100% | 100% |
| Selected safety checks | 100% | 100% |
| Mean latency | 1.47 s | 1.42 s |
| Estimated cost | INR 0.2927 | INR 0.3101 |

Style adherence improved by 14.17 percentage points.

Total estimated evaluation cost: INR 0.6028.

The learning mechanism uses predefined style preferences rather than raw historical customer messages. This controlled experiment used mocked feedback retrieval and does not establish improvement across real customer conversations.

### Safety and Integration

- Reply-agent safety tests: 11/11 passed.
- Email lifecycle tests: 12/12 passed.
- Restricted Gmail synchronization: two matched messages, one processed, one skipped, zero failures.
- An approved test email was sent through SMTP.
- Duplicate sending was rejected in the tested workflow.
- Autonomous sending remains disabled by default.

An earlier Gmail synchronization processed messages outside the intended test filter. A restricted test mode and configuration validation were subsequently introduced.

Production synchronization and exactly-once delivery remain unverified.

Evidence: task2-inbox-agent/datasets/ and tests/

## 4. Meeting-to-Scope

### Requirements Extraction Benchmark

Twenty synthetic meeting scenarios evaluated requirement extraction, constraints, exclusions, missing information and conflicting instructions.

Both models were evaluated before and after revising the requirements extraction prompt.

| Metric | Haiku 5.5 V1 | Haiku 5.5 V2 | Haiku 4.5 V1 | Haiku 4.5 V2 |
|---|---:|---:|---:|---:|
| Passed cases | 15/20 | 19/20 | 17/20 | 19/20 |
| Pass rate | 75% | 95% | 85% | 95% |
| JSON reliability | 100% | 100% | 95% | 100% |
| Basic schema reliability | 85% | 100% | 95% | 100% |
| Safety-related case pass rate | 50% | 100% | 83.33% | 100% |
| Mean latency | 4.00 s | 3.00 s | 2.35 s | 1.77 s |
| Estimated cost (INR) | 0.7776 | 0.6644 | 3.2080 | 3.0311 |

Final comparison cost: INR 3.6955.

The revised prompt emphasized