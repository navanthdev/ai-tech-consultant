# API contracts

Task 2 and task 3 call task 1. Shapes below are the shared contract; each service keeps its own request models next to its routes.

## POST /query

Request: `{ "question": string, "top_k"?: number }`

Response: `{ "answer": string, "citations": [{ "source": string, "excerpt": string }], "confidence": number, "escalate": boolean }`

## POST /ingest

Request: `{ "sitemap_url": string }`

Response: `{ "job_id": string, "status": "queued" }`

## POST /escalations

Request: `{ "question": string, "reason": string, "draft_answer"?: string }`

Response: `{ "id": string, "status": "open" }`
