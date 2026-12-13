
"""Generate text embeddings using Voyage AI."""

import voyageai

from app.config import settings


def get_embedding_client():
    """Create a Voyage AI client."""

    if not settings.voyage_api_key:
        raise ValueError("VOYAGE_API_KEY is missing from .env")

    return voyageai.Client(api_key=settings.voyage_api_key)


def generate_embeddings(
    texts: list[str],
    input_type: str = "document",
) -> list[list[float]]:
    """Convert text into numerical embedding vectors."""

    if not texts:
        return []

    if input_type not in ("document", "query"):
        raise ValueError("input_type must be document or query")

    client = get_embedding_client()

    result = client.embed(
        texts=texts,
        model=settings.voyage_model,
        input_type=input_type,
    )

    return result.embeddings
