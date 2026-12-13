import os
import httpx

from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv(
    "KNOWLEDGE_BASE_URL",
    "http://127.0.0.1:8081"
).rstrip("/")


def query(question: str) -> dict:

    try:
        response = httpx.post(
            f"{BASE_URL}/query",
            json={
                "question": question,
                "top_k": 5
            },
            timeout=60.0
        )

        response.raise_for_status()

        return response.json()

    except (httpx.HTTPError, ValueError) as exc:

        return {
            "answer": "",
            "citations": [],
            "confidence": 0.0,
            "escalate": True,
            "error": str(exc)
        }