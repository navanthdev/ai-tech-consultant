
from app.database.connection import SessionLocal
from app.services.embedding_service import generate_and_store_embeddings

db = SessionLocal()

try:
    result = generate_and_store_embeddings(db)
    print(result)
finally:
    db.close()
