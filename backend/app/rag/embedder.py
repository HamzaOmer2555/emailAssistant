import torch
from sentence_transformers import SentenceTransformer
from typing import List


class MultilingualEmbedder:
    """
    Local multilingual embedding model supporting Arabic and English.
    Uses intfloat/multilingual-e5-large — 1024 dimensions, strong Arabic support.
    """

    MODEL_NAME = "intfloat/multilingual-e5-large"

    def __init__(self):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Loading embedding model on {device}...")
        self.model = SentenceTransformer(self.MODEL_NAME, device=device)
        self.dimension = self.model.get_sentence_embedding_dimension()
        print(f"Embedding model loaded. Dimension: {self.dimension}")

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """
        Embed a list of texts. Prefixes with 'passage:' per e5 model convention.
        """
        prefixed = [f"passage: {t}" for t in texts]
        embeddings = self.model.encode(
            prefixed,
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=len(texts) > 100,
        )
        return embeddings.tolist()

    def embed_query(self, query: str) -> List[float]:
        """
        Embed a single query. Prefixes with 'query:' per e5 model convention.
        """
        prefixed = f"query: {query}"
        embedding = self.model.encode(
            [prefixed],
            normalize_embeddings=True,
        )
        return embedding[0].tolist()


# Singleton — loaded once at startup
embedder = MultilingualEmbedder()
