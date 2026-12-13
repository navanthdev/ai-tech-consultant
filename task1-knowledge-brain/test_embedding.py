
from app.rag.embeddings import generate_embeddings

texts = [
    "How can I change my website logo?"
]

try:
    vectors = generate_embeddings(texts)

    print("Embedding generated successfully!")
    print("Vector dimensions:", len(vectors[0]))
    print("First five values:", vectors[0][:5])

except Exception as error:
    print("Embedding failed:", error)
