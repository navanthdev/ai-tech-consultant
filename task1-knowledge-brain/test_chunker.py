
from app.rag.chunker import chunk

document = {
    "url": "https://example.com/articles/123",
    "title": "Website Configuration",
    "text": " ".join(["website configuration"] * 500),
}

chunks = chunk(document)

print("Total chunks:", len(chunks))
print("First chunk:", chunks[0])
print("Second chunk:", chunks[1])
