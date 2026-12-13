
from app.ingestion.parser import parse_html

html = """
<html>
<head>
    <title>Test Support Article</title>
    <meta property="og:description" content="Test description">
</head>
<body>
    <article class="article-body">
        <h1>How to configure your website</h1>
        <p>Open your dashboard.</p>
        <p>Click Settings to continue.</p>
        <img src="/images/settings.png" alt="Settings screenshot">
    </article>
</body>
</html>
"""

page = parse_html(
    html,
    "https://example.com/articles/123"
)

print("Title:", page.title)
print("Text:", page.text)
print("Metadata:", page.metadata)
print("Images:", page.images)
