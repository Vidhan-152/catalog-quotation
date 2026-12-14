from functools import lru_cache
from sentence_transformers import SentenceTransformer
from app.core.config import get_settings

@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(get_settings().EMBEDDING_MODEL)

def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    vectors = _model().encode(
        texts,
        batch_size=64,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    return vectors.tolist()