def chunk_transcript(
    transcript: str,
    max_chars: int = 12000,
    overlap: int = 500
) -> list[str]:

    if not transcript.strip():
        raise ValueError("Transcript is empty")

    if max_chars <= 0 or not 0 <= overlap < max_chars:
        raise ValueError("Invalid chunk configuration")

    if len(transcript) <= max_chars:
        return [transcript]

    chunks = []
    start = 0

    while start < len(transcript):

        end = min(start + max_chars, len(transcript))

        if end < len(transcript):
            boundary = transcript.rfind(
                "\n",
                start + max_chars // 2,
                end
            )

            if boundary != -1:
                end = boundary + 1

        chunks.append(transcript[start:end])

        if end == len(transcript):
            break

        start = max(start + 1, end - overlap)

    return chunks