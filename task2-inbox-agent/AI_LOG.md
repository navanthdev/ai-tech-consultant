# AI Evaluation Log

## Task 2 � Email Classification

- Dataset: datasets/customer-emails.json
- Records: 50
- Prompt version: Current classifier prompt (version not formally tagged)
- Correct predictions: 50
- Incorrect predictions: 0
- Accuracy: 100%
- Results: datasets/evaluation-results.json
- Status: Passed

## Task 2 � Reply Grounding

- Dataset: Live Gmail integration tests
- Prompt version: Updated reply-agent grounding gate
- Unsupported question: Tested
- Safe acknowledgement: Verified
- Citations: Empty when knowledge is insufficient
- Human review: Required
- Status: Passed for unsupported-question scenario

## Task 2 � Supported Reply Grounding

- Dataset: Live Gmail integration
- Status: Pending end-to-end verification

## Task 2 � Human Approval

- Manual approval and SMTP delivery: Previously tested
- Low-confidence draft handling: Requires formal evaluation record

### Classification Performance

- Average latency: 1618 ms
- Median latency: 1571 ms
- Minimum latency: 1080 ms
- Maximum latency: 2653 ms
- Total evaluated: 50
- Accuracy: 100%

### Reply Agent Integration Test

- Test: Unsupported refund guarantee
- Knowledge escalation: true
- Knowledge confidence: 0.22 (from previous Task 1 test)
- Generated reply: Safe acknowledgement
- Citations: Empty
- Human review: Required
- Unsupported claims: None observed
- Customer email sent: No
- Status: Passed

## Task 2 - Deterministic Reply Safety Evaluation

- Dataset: tests/reply-agent-safety-test.ts
- Prompt version: Updated reply-agent grounding gate
- Test scenarios: 3
- Low confidence (0.22): Passed
- Borderline confidence (0.40): Passed
- High confidence (0.85): Passed
- Claude bypassed for insufficient knowledge: Verified
- Claude invoked for sufficient knowledge: Verified
- Passed: 3
- Failed: 0
- Accuracy: 100%
- Status: Passed
- Note: High-confidence test uses mocked knowledge and mocked Claude.

## Task 2 - Supported Reply Grounding

- Dataset: Live Gmail integration
- Email ID: gmail-1-3980
- Prompt version: Updated reply-agent grounding gate
- Intent: how_to
- Classification confidence: 0.95
- Knowledge retrieval: Successful
- Answer generation: Successful
- Citation: Relevant BrilliantDirectories support article
- Human review: Not required by classifier/reply logic
- Database status: pending_approval
- Status: Passed