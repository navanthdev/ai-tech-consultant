
"""Compare old and new chunking strategies."""

import json
from pathlib import Path

from app.rag.chunker import chunk


DATASET_PATH = Path("evaluation/dataset.json")
REPORT_PATH = Path("evaluation/chunk_comparison.json")


def old_chunk(text, chunk_size=800, overlap=120):
    words = text.split()
    step = chunk_size - overlap

    return [
        " ".join(words[start:start + chunk_size])
        for start in range(0, len(words), step)
    ]


def main():
    dataset = json.loads(
        DATASET_PATH.read_text(encoding="utf-8")
    )

    results = []

    for item in dataset:
        text = (
            item["question"] + "\n\n"
            + item["expected_answer"]
        )

        old = old_chunk(text)

        new = chunk(
            {
                "text": text,
                "title": item["reference_source"],
            }
        )

        results.append({
            "id": item["id"],
            "question": item["question"],
            "old_chunk_count": len(old),
            "new_chunk_count": len(new),
            "old_total_words": sum(
                len(value.split()) for value in old
            ),
            "new_total_words": sum(
                len(value["content"].split())
                for value in new
            ),
        })

    REPORT_PATH.write_text(
        json.dumps(results, indent=4),
        encoding="utf-8",
    )

    print(json.dumps(results, indent=4))
    print("Comparison saved:", REPORT_PATH)


if __name__ == "__main__":
    main()
