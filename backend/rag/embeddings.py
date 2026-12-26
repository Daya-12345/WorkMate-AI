"""Local Sentence Transformers embedding service (384-dimensional vectors)."""

from functools import lru_cache
import logging

from sentence_transformers import SentenceTransformer

from backend.core.config import get_settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Generates and validates local embeddings using Sentence Transformers."""

    def __init__(
        self,
        model_name: str | None = None,
        expected_dimension: int | None = None,
        model: SentenceTransformer | None = None,
    ) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.expected_dimension = expected_dimension or settings.EMBEDDING_DIMENSION
        self._model: SentenceTransformer | None = model

    def _load_model(self) -> SentenceTransformer:
        """Lazily load and cache the SentenceTransformer model."""
        if self._model is None:
            try:
                logger.info("Loading local embedding model: %s", self.model_name)
                self._model = SentenceTransformer(self.model_name)
            except Exception as exc:
                logger.error("Failed to load embedding model '%s': %s", self.model_name, exc)
                raise RuntimeError(
                    f"Could not load embedding model '{self.model_name}': {exc}"
                ) from exc
        return self._model

    def _validate_vector(self, vector: list[float]) -> list[float]:
        """Ensure embedding vector matches the configured dimension."""
        if len(vector) != self.expected_dimension:
            raise ValueError(
                f"Invalid embedding dimension: expected {self.expected_dimension}, "
                f"got {len(vector)}."
            )
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized 384-dimensional embeddings for a list of texts."""
        if not texts:
            return []
        model = self._load_model()
        try:
            raw_vectors = model.encode(texts, normalize_embeddings=True)
            vectors: list[list[float]] = []
            for vec in raw_vectors:
                as_list = [float(x) for x in vec]
                vectors.append(self._validate_vector(as_list))
            return vectors
        except ValueError:
            raise
        except Exception as exc:
            logger.error("Embedding generation failed: %s", exc)
            raise RuntimeError(f"Embedding generation failed: {exc}") from exc

    def embed_query(self, query: str) -> list[float]:
        """Generate a normalized 384-dimensional embedding for a single query."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Query text cannot be empty for embedding generation.")
        return self.embed_documents([cleaned])[0]


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    """Return a cached EmbeddingService instance to avoid reloading the model."""
    return EmbeddingService()
