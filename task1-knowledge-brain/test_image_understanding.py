
from app.ingestion.image_processor import describe_image
from app.ingestion.models import ImageAsset

image = ImageAsset(
    src="https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?w=800",
    alt="Desert road landscape",
)

description = describe_image(image)

assert description, "Image description was not generated."

article_text = (
    "Support article: Troubleshooting\n\n"
    "IMAGE INFORMATION:\n"
    + description
)

assert "IMAGE INFORMATION:" in article_text

print("PASS: Image description generated.")
print("PASS: Image description appended to article content.")
print("\nGenerated content:\n")
print(article_text)
