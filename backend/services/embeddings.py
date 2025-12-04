import warnings
# Suppress FutureWarnings from transformers library (PyTorch deprecation warnings)
warnings.filterwarnings("ignore", category=FutureWarning, module="transformers")
warnings.filterwarnings("ignore", message=".*torch.utils._pytree.*")

from typing import Optional
import numpy as np

from core.config import settings


class EmbeddingsProvider:
    def get_embedding(self, text: str) -> np.ndarray:
        raise NotImplementedError

    def get_dimension(self) -> int:
        raise NotImplementedError


class OpenAIEmbeddingsProvider(EmbeddingsProvider):
    def __init__(self):
        from openai import OpenAI
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)

    def get_embedding(self, text: str) -> np.ndarray:
        response = self.client.embeddings.create(
            input=text,
            model=settings.EMBEDDING_MODEL
        )
        return np.array(response.data[0].embedding, dtype="float32")

    def get_dimension(self) -> int:
        return settings.EMBEDDING_DIMENSION


class LocalEmbeddingsProvider(EmbeddingsProvider):
    def __init__(self, model_path: Optional[str] = None, model_name: Optional[str] = None):
        from sentence_transformers import SentenceTransformer
        import torch
        
        # Check if CUDA is actually available, not just configured
        if settings.USE_GPU and torch.cuda.is_available():
            device = "cuda"
            print(f"✅ Using GPU for embeddings: {torch.cuda.get_device_name(0)}")
        else:
            device = "cpu"
            if settings.USE_GPU:
                print("⚠️  GPU configured but not available, using CPU for embeddings")
            else:
                print("ℹ️  Using CPU for embeddings (GPU disabled in config)")
        
        load_path = model_path or model_name or settings.LOCAL_EMBEDDINGS_MODEL
        self.model = SentenceTransformer(load_path, device=device)

    def get_embedding(self, text: str) -> np.ndarray:
        vector = self.model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
        return vector.astype("float32")

    def get_dimension(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())


def create_embeddings_provider() -> EmbeddingsProvider:
    provider = settings.EMBEDDINGS_PROVIDER.lower()
    if provider == "local":
        return LocalEmbeddingsProvider(
            model_path=settings.LOCAL_EMBEDDINGS_MODEL_PATH or None,
            model_name=settings.LOCAL_EMBEDDINGS_MODEL,
        )
    return OpenAIEmbeddingsProvider()


