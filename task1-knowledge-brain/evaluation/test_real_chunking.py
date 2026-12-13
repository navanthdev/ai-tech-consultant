
from app.database.connection import SessionLocal
from app.database.models import Document
from app.rag.chunker import chunk


def old_chunk(text, chunk_size=800, overlap=120):
    words = text.split()
    step = chunk_size - overlap

    return [
        " ".join(words[start:start + chunk_size])
        for start in range(0, len(words), step)
    ]


db = SessionLocal()

try:
    document = db.get(Document, 3)

    if document is None:
        raise ValueError("Document 3 not found")

    old_chunks = old_chunk(document.content)

    new_chunks = chunk({
        "url": document.url,
        "title": document.title,
        "text": document.content,
    })

    print("\nOLD CHUNKING")
    for index, item in enumerate(old_chunks):
        print(
            f"Chunk {index}: "
            f"{len(item.split())} words, "
            f"{len(item)} characters"
        )

    print("\nNEW CHUNKING")
    for item in new_chunks:
        content = item["content"]
        print(
            f"Chunk {item['chunk_index']}: "
            f"{len(content.split())} words, "
            f"{len(content)} characters"
        )

    print("\nSUMMARY")
    print("Old chunk count:", len(old_chunks))
    print("New chunk count:", len(new_chunks))

finally:
    db.close()
