
"""Create paragraph- and sentence-aware retrieval chunks."""

import re
from typing import Any


def split_sentences(text: str) -> list[str]:
    """Split text into sentence-like units."""

    return [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+", text.strip())
        if item.strip()
    ]


def chunk(
    document: dict[str, Any],
    *,
    chunk_size: int = 400,
    overlap: int = 60,
) -> list[dict[str, Any]]:
    """Split documents while preserving sentence boundaries."""

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Invalid overlap value")

    text = document.get("text", "").strip()

    if not text:
        return []

    paragraphs = [
        re.sub(r"\s+", " ", paragraph).strip()
        for paragraph in re.split(r"\n\s*\n", text)
        if paragraph.strip()
    ]

    chunks = []
    total_words = len(text.split())
    current_sentences = []
    current_words = 0

    def save_chunk(sentences):
        if not sentences:
            return

        content = " ".join(sentences).strip()

        chunks.append({
            "chunk_index": len(chunks),
            "content": content,
            "metadata": {
                "source_url": document.get("url", ""),
                "title": document.get("title", ""),
                "total_words": total_words,
            },
        })

    def retain_overlap(sentences):
        retained = []
        count = 0

        for sentence in reversed(sentences):
            size = len(sentence.split())

            if count + size > overlap:
                break

            retained.insert(0, sentence)
            count += size

        return retained, count

    for paragraph in paragraphs:
        sentences = split_sentences(paragraph)

        for sentence in sentences:
            sentence_words = sentence.split()
            size = len(sentence_words)

            if size > chunk_size:
                if current_sentences:
                    save_chunk(current_sentences)
                    current_sentences, current_words = (
                        retain_overlap(current_sentences)
                    )

                # Hard split only for exceptionally long sentences.
                for start in range(0, size, chunk_size):
                    save_chunk([
                        " ".join(
                            sentence_words[start:start + chunk_size]
                        )
                    ])

                continue

            if current_words + size > chunk_size:
                previous = current_sentences

                save_chunk(previous)

                current_sentences, current_words = (
                    retain_overlap(previous)
                )

            current_sentences.append(sentence)
            current_words += size

    if current_sentences:
        save_chunk(current_sentences)

    return chunks
