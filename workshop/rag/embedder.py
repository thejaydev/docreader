"""STEP 3 - EMBED: turn text into a list of numbers (a vector).

Texts with a similar MEANING get similar vectors, even if they share no words.
That is what lets us search by meaning instead of by exact words.
Run it alone:  python -m rag.embedder
"""

from sentence_transformers import SentenceTransformer

from rag import config  # noqa: F401  (loads workshop/.env first, so HF_TOKEN is known before the model downloads)

MODEL_NAME = "all-MiniLM-L6-v2"  # small, fast, runs on a laptop CPU; gives 384 numbers per text

# Load the model once when this file is imported (loading takes a few seconds).
_model = SentenceTransformer(MODEL_NAME)


def embed(texts: list[str]) -> list[list[float]]:
    """Return one vector per text."""
    # normalize_embeddings=True makes every vector length 1, so comparing two vectors
    # later is a simple multiplication (dot product) = cosine similarity.
    return _model.encode(texts, normalize_embeddings=True).tolist()


def similarity(first: str, second: str) -> float:
    """Cosine similarity of two texts: near 1 = same meaning, near 0 = unrelated."""
    first_vector, second_vector = embed([first, second])
    return sum(a * b for a, b in zip(first_vector, second_vector))


def similarities(question: str, texts: list[str]) -> list[float]:
    """Cosine similarity between one question and each text (one embedding call for all of them)."""
    if not texts:
        return []
    question_vector, *text_vectors = embed([question, *texts])
    return [sum(a * b for a, b in zip(question_vector, vector)) for vector in text_vectors]


if __name__ == "__main__":
    pairs = [
        ("Who runs the marine ecology capstone?", "Dr. Nandini Joshi is responsible for the capstone."),
        ("Who runs the marine ecology capstone?", "The canteen opens at eight."),
    ]
    for first, second in pairs:
        print(f"{similarity(first, second):.2f}  {first!r} vs {second!r}")
