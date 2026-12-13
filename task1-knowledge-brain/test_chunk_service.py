
from app.database.connection import SessionLocal
from app.services.chunk_services import create_all_chunks

db = SessionLocal()

try:
    result = create_all_chunks(db)
    print(result)
finally:
    db.close()
