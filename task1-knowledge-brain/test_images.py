
from bs4 import BeautifulSoup
from app.ingestion.image_processor import extract_images

html = """
<img src="/a.png" alt="  Screenshot   one  ">
<img src="/a.png">
"""

soup = BeautifulSoup(html, "html.parser")

result = extract_images(
    soup,
    "https://example.com/article"
)

for image in result:
    print(image)
