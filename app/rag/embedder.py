from functools import lru_cache

from sentence_transformers import SentenceTransformer

MODEL_NAME = "intfloat/multilingual-e5-small"
EMBEDDING_DIM = 384


@lru_cache(maxsize=1)
def get_model() -> SentenceTransformer:
    """Modeli bir dəfə yükləyir və yaddaşda saxlayır."""
    return SentenceTransformer(MODEL_NAME)


def embed_passages(texts: list[str]) -> list[list[float]]:
    """Sənəd chunk-larını vektora çevirir."""
    prefixed = [f"passage: {t}" for t in texts]
    vectors = get_model().encode(prefixed, normalize_embeddings=True)
    return vectors.tolist()

def embed_query(text: str) -> list[float]:
    """Sual mətnini vektora çevirir."""
    vectors = get_model().encode([f"query: {text}"], normalize_embeddings=True)
    return vectors[0].tolist()