
"""Inspect retrieval quality for Knowledge Brain."""

from app.database.connection import SessionLocal
from app.rag.retriever import retrieve_chunks


QUESTIONS = [
    "Where are email accounts managed?",
    "How do I access the Mailboxes tab?",
    "Can I create a mailbox without a custom domain?",
]


def main():
    db = SessionLocal()

    try:
        for question in QUESTIONS:
            print("\n" + "=" * 70)
            print("QUESTION:", question)

            chunks = retrieve_chunks(
                db=db,
                question=question,
                top_k=5,
            )

            if not chunks:
                print("No chunks retrieved.")
                continue

            scores = [
                item["score"]
                for item in chunks
            ]

            print("\nRETRIEVAL SUMMARY")
            print("Chunks:", len(chunks))
            print("Highest score:", max(scores))
            print("Lowest score:", min(scores))
            print("Average score:", sum(scores) / len(scores))

            print("\nRETRIEVED CHUNKS")

            for rank, item in enumerate(chunks, start=1):
                print(f"\nRank: {rank}")
                print("Score:", round(item["score"], 4))
                print("Title:", item["title"])
                print("Source:", item["source_url"])
                print("Content:", item["content"][:500])

    finally:
        db.close()


if __name__ == "__main__":
    main()
