"""Step 3: turn text into vectors, so that similar meaning means a similar vector."""

from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"

_model = SentenceTransformer(MODEL_NAME)


def embed(texts: list[str]) -> list[list[float]]:
    """Return one normalised vector per text."""
    return _model.encode(texts, normalize_embeddings=True).tolist()


def similarity(first: str, second: str) -> float:
    """Cosine similarity of two texts (vectors are normalised, so a dot product is enough)."""
    first_vector, second_vector = embed([first, second])
    return sum(a * b for a, b in zip(first_vector, second_vector))


if __name__ == "__main__":
    pairs = [
        ("Who runs the marine ecology capstone?", "Dr. Nandini Joshi is responsible for the capstone."),
        ("Who runs the marine ecology capstone?", "The canteen opens at eight."),
    ]
    for first, second in pairs:
        print(f"{similarity(first, second):.2f}  {first!r} vs {second!r}")
