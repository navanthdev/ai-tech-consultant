# Task 1 — Knowledge brain

Python FastAPI service that will answer questions from the Brilliant Directories Support Center. This milestone covers ingestion only. Chunking, embeddings, Claude answers, and the query API are not implemented yet.

## What works now

1. Read the public sitemap at `https://support.brilliantdirectories.com/support/sitemap.xml` (including a sitemap index).
2. Keep article URLs (`/support/solutions/articles/...`) and cap how many are fetched.
3. Fetch pages one at a time with a delay, retries, and per-URL failure records.
4. Skip URLs disallowed by `robots.txt`.
5. Extract the article title, body text, URL, metadata, and in-article images.

`POST /query`, `POST /ingest`, and `POST /escalations` still raise `NotImplementedError`.

## Setup

From `task1-knowledge-brain`, using the repo virtual environment:

```powershell
..\venv\Scripts\python.exe -m pip install -r requirements.txt
..\venv\Scripts\python.exe -m pytest
```

Copy the Task 1 keys from the repo `.env.example` into a `.env` file before later milestones. No API key is required for ingestion.

`CRAWL_MAX_PAGES` defaults to 20. The live sitemap has about 1,560 articles. Set `CRAWL_MAX_PAGES=0` only when you intend to crawl all of them. The default delay is 1 second between requests.

## Modules

| File | Role |
| --- | --- |
| `app/config.py` | Environment settings. |
| `app/ingestion/sitemap.py` | Parse and fetch sitemap XML. |
| `app/ingestion/crawler.py` | Polite HTTP fetch with retries. |
| `app/ingestion/parser.py` | Article title, text, and metadata. |
| `app/ingestion/image_processor.py` | Image URL and alt text from the article body. |
| `app/services/ingestion_service.py` | Wire the steps into one report. |

Storage, chunking, and answer generation are still empty stubs under `app/database`, `app/rag`, and `app/prompts`.
