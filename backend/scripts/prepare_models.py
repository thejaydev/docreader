"""Download the embedding model and, if set, the reranker. Run once while online:

python -m scripts.prepare_models
"""

from app.core.config import load_settings


def main() -> None:
    from sentence_transformers import SentenceTransformer

    settings = load_settings()
    settings.embedding_cache_dir.mkdir(parents=True, exist_ok=True)
    model = SentenceTransformer(
        settings.embedding_model,
        cache_folder=str(settings.embedding_cache_dir),
        device="cpu",
    )
    print(
        f"{settings.embedding_model}: {model.get_embedding_dimension()} dimensions, "
        f"cached in {settings.embedding_cache_dir}"
    )
    if settings.rerank_model:
        from sentence_transformers import CrossEncoder

        CrossEncoder(
            settings.rerank_model,
            cache_folder=str(settings.embedding_cache_dir),
            device="cpu",
        )
        print(f"{settings.rerank_model}: cached in {settings.embedding_cache_dir}")


if __name__ == "__main__":
    main()
