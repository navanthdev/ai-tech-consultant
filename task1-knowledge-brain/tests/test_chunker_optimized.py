
from app.rag.chunker import chunk


def test_empty_document():
    assert chunk({"text": ""}) == []


def test_single_paragraph():
    result = chunk({
        "text": "Email accounts are managed in Domain Manager."
    })

    assert len(result) == 1
    assert "Domain Manager" in result[0]["content"]


def test_paragraphs_are_preserved():
    result = chunk({
        "text": (
            "First paragraph contains information.\n\n"
            "Second paragraph contains more information."
        )
    })

    assert len(result) == 1
    assert "First paragraph" in result[0]["content"]
    assert "Second paragraph" in result[0]["content"]


def test_large_document_creates_multiple_chunks():
    text = " ".join(
        [f"word{i}" for i in range(1000)]
    )

    result = chunk(
        {"text": text},
        chunk_size=100,
        overlap=20,
    )

    assert len(result) > 1

    for item in result:
        assert len(item["content"].split()) <= 100


def test_chunk_metadata():
    result = chunk({
        "url": "https://example.com",
        "title": "Email Accounts",
        "text": "Email accounts are managed here.",
    })

    assert result[0]["metadata"]["source_url"] == (
        "https://example.com"
    )

    assert result[0]["metadata"]["title"] == "Email Accounts"


def test_invalid_overlap():
    try:
        chunk(
            {"text": "Test content"},
            chunk_size=100,
            overlap=100,
        )
        assert False, "Expected ValueError"
    except ValueError:
        pass
