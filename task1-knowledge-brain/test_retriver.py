
from app.database.connection import SessionLocal
from app.rag.retriever import retrieve_chunks

db = SessionLocal()

try:
    results = retrieve_chunks(
        db,
        "How can I manage my website?",
        top_k=3,
    )

    for result in results:
        print("\nTitle:", result["title"])
        print("Similarity:", round(result["score"], 4))
        print("Source:", result["source_url"])
        print("Content:", result["content"][:200])

finally:
    db.close()
