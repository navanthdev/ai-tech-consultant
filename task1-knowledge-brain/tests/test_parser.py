from app.ingestion.parser import parse_html

ARTICLE = """
<html>
  <head>
    <title>Ignored title</title>
    <meta property="og:title" content="OG title" />
    <meta property="og:description" content="How to import categories." />
    <meta property="og:url" content="https://example.com/support/solutions/articles/500-import" />
    <meta property="og:site_name" content="Solution Center" />
  </head>
  <body>
    <img src="https://example.com/banner.png" alt="Site banner" />
    <article class="article-body" id="article-body">
      <h1 class="post-title">How To Import Categories</h1>
      <p class="the-article-link">Link: https://example.com/canonical</p>
      <p>Create a CSV with three levels.&nbsp; Save it as UTF-8.</p>
      <img src="/files/sample.png" alt="CSV sample" />
      <img src="https://example.com/files/sample.png" alt="duplicate" />
    </article>
  </body>
</html>
"""

LISTING = "<html><head><title>Folders</title></head><body><div>Category list</div></body></html>"


def test_parse_article_keeps_body_metadata_and_article_images():
    page = parse_html(
        ARTICLE,
        "https://example.com/support/solutions/articles/500-import",
        lastmod="2026-02-01T00:00:00+00:00",
    )
    assert page.page_type == "article"
    assert page.title == "How To Import Categories"
    assert "Create a CSV with three levels." in page.text
    assert "Link:" not in page.text
    assert page.metadata["article_id"] == "500"
    assert page.metadata["description"] == "How to import categories."
    assert page.metadata["lastmod"] == "2026-02-01T00:00:00+00:00"
    assert [str(image.src) for image in page.images] == ["https://example.com/files/sample.png"]
    assert page.images[0].alt == "CSV sample"


def test_parse_listing_is_not_an_article():
    page = parse_html(LISTING, "https://example.com/support/solutions")
    assert page.page_type == "other"
    assert page.title == "Folders"
    assert page.images == []
