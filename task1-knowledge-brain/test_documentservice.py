
from sqlalchemy import select

from app.database.connection import SessionLocal
from app.database.models import Document
from app.ingestion.models import ParsedPage
from app.services.document_services import save_documents


test_url = "https://example.com/test-knowledge-article"

page = ParsedPage(
    url=test_url,
    title="Test Knowledge Article",
    text="This is a sample article for testing MySQL document storage.",
    metadata={"source": "test"},
    images=[],
    page_type="article",
)

db = SessionLocal()

try:
    # First save
    result1 = save_documents(db, [page])
    print("First save:", result1)

    # Second save should not create a duplicate
    result2 = save_documents(db, [page])
    print("Second save:", result2)

    document = db.scalar(
        select(Document).where(Document.url == test_url)
    )

    print("Document found:", document is not None)
    if document:
        print("Title:", document.title)
        print("Content:", document.content)

finally:
    # Remove the temporary test record
    document = db.scalar(
        select(Document).where(Document.url == test_url)
    )
    if document:
        db.delete(document)
        db.commit()

    db.close()
