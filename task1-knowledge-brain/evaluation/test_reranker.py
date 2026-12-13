
from app.database.connection import SessionLocal
from app.rag.retriever import retrieve_chunks
from app.rag.reranker import rerank_chunks


def main():
    question = "Where are email accounts managed?"

    db = SessionLocal()

    try:
        candidates = retrieve_chunks(
            db,
            question,
            top_k=10,
            use_hybrid=True,
        )

        results = rerank_chunks(
            question,
            candidates,
            top_k=5,
        )

        print("\nRERANKED RESULTS")

        for item in results:
            print(
                item["chunk_id"],
                round(item["reranker_score"], 4),
                item["title"],
            )

    finally:
        db.close()


if __name__ == "__main__":
    main()
