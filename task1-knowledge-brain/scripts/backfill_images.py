
"""Backfill image descriptions for all existing documents."""

from sqlalchemy import select

from app.database.connection import SessionLocal
from app.database.models import Document
from app.ingestion.models import ImageAsset
from app.ingestion.image_processor import describe_image


def backfill_all_documents():
    db = SessionLocal()

    total_images = 0
    successful = 0
    failed = 0

    try:
        documents = db.scalars(
            select(Document).where(
                Document.is_active.is_(True)
            )
        ).all()

        print(f"Found {len(documents)} active documents.")

        for document in documents:
            images = document.images or []

            if not images:
                continue

            print(f"\nProcessing: {document.title}")

            updated_images = []

            for index, image_data in enumerate(images, start=1):
                image = ImageAsset.model_validate(image_data)

                total_images += 1

                if image.description:
                    successful += 1
                    updated_images.append(
                        image.model_dump(mode="json")
                    )
                    print(f"Image {index}: Already described.")
                    continue

                print(f"Processing image {index}/{len(images)}")

                description = describe_image(image)

                updated_image = image.model_copy(
                    update={"description": description}
                )

                updated_images.append(
                    updated_image.model_dump(mode="json")
                )

                if description:
                    successful += 1
                    print("Description generated successfully.")
                else:
                    failed += 1
                    print("Description unavailable.")

            document.images = updated_images

            # Save each document independently.
            try:
                db.commit()
            except Exception:
                db.rollback()
                raise

        print("\n========== BACKFILL SUMMARY ==========")
        print("Total images:", total_images)
        print("Successful descriptions:", successful)
        print("Failed descriptions:", failed)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    backfill_all_documents()
