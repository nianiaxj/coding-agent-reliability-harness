"""Word-level sliding-window text chunker (used in RAG pipelines)."""


def chunk_words(text: str, chunk_size: int = 5, overlap: int = 2) -> list[str]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be >= 1")
    # BUG 1: does not reject overlap >= chunk_size or overlap < 0
    words = text.split()
    if not words:
        return []
    step = chunk_size - overlap
    chunks = []
    # BUG 2: range stops early or duplicates trailing chunks
    for i in range(0, len(words) - chunk_size, step):
        chunks.append(" ".join(words[i : i + chunk_size]))
    return chunks
