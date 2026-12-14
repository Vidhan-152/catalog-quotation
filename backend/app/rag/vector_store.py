"""ChromaDB access. Two collections: product descriptions and page passages.

Chroma only finds candidates. It never stores or returns prices or tax;
those always come from PostgreSQL.
"""

from functools import lru_cache
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import get_settings
from app.core.errors import AppError

PRODUCTS = "products"
PAGES = "pages"
_BATCH_SIZE = 256


@lru_cache(maxsize=1)
def _client() -> Any:
    directory = get_settings().CHROMA_PERSIST_DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    _check_embedding_model(directory)
    return chromadb.PersistentClient(
        path=str(directory),
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def _check_embedding_model(directory) -> None:
    """Vectors from different models cannot be compared, so refuse a mismatch."""
    model = get_settings().EMBEDDING_MODEL
    marker = directory / "embedding_model.txt"
    if not marker.exists():
        marker.write_text(model, encoding="utf-8")
        return
    stored = marker.read_text(encoding="utf-8").strip()
    if stored != model:
        raise AppError(
            f"The vector database was built with '{stored}' but EMBEDDING_MODEL is '{model}'. "
            "Delete the chroma folder and index the catalogs again.",
            code="embedding_model_mismatch",
        )


def _collection(name: str) -> Any:
    return _client().get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,  # we always pass our own embeddings
    )


def build_where(catalog_id: str | None = None, manufacturer_key: str | None = None) -> dict | None:
    conditions = []
    if catalog_id:
        conditions.append({"catalog_id": catalog_id})
    if manufacturer_key:
        conditions.append({"manufacturer_key": manufacturer_key})
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def delete_catalog(catalog_id: str) -> None:
    for name in (PRODUCTS, PAGES):
        _collection(name).delete(where={"catalog_id": catalog_id})


def replace_catalog(catalog_id: str, products: list[dict], pages: list[dict]) -> None:
    """Remove a catalog's old vectors and add the given documents.

    Each document is {"id": str, "text": str, "metadata": dict}.
    """
    from app.rag.embeddings import embed_texts

    for name, documents in ((PRODUCTS, products), (PAGES, pages)):
        collection = _collection(name)
        collection.delete(where={"catalog_id": catalog_id})
        for start in range(0, len(documents), _BATCH_SIZE):
            batch = documents[start:start + _BATCH_SIZE]
            texts = [d["text"] for d in batch]
            collection.upsert(
                ids=[d["id"] for d in batch],
                documents=texts,
                embeddings=embed_texts(texts),
                metadatas=[d["metadata"] for d in batch],
            )


def query(name: str, text: str, n_results: int, where: dict | None = None) -> list[dict]:
    """Return [{"id", "text", "metadata", "score"}], best first. score = cosine similarity."""
    from app.rag.embeddings import embed_texts

    collection = _collection(name)
    total = collection.count()
    if total == 0:
        return []

    result = collection.query(
        query_embeddings=embed_texts([text]),
        n_results=min(n_results, total),
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    return [
        {"id": item_id, "text": document, "metadata": metadata, "score": 1.0 - distance}
        for item_id, document, metadata, distance in zip(
            result["ids"][0],
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0],
        )
    ]