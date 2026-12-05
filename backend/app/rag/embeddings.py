"""Turns text into vectors with a local Ollama model (SI-6, decisions A20).

nomic-embed-text was trained with a label in front of each text, and gives clearly better
results with it: documents get "search_document: " and questions get "search_query: ".
"""

import httpx
import ollama
from langchain_ollama import OllamaEmbeddings

from app.core.config import Settings

DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


class EmbeddingError(Exception):
    """The message is shown to the user."""


def build_model(settings: Settings):
    """The LangChain embedding model. (Tests replace this with a fake.)"""
    return OllamaEmbeddings(
        model=settings.embedding_model,
        base_url=settings.ollama_base_url,
        client_kwargs={"timeout": settings.ollama_timeout_seconds},
    )


def _embed(texts: list[str], settings: Settings) -> list[list[float]]:
    name = settings.embedding_model
    try:
        vectors = build_model(settings).embed_documents(texts)
    except (httpx.ConnectError, ConnectionError) as error:
        raise EmbeddingError(
            f"Cannot connect to Ollama at {settings.ollama_base_url}. Start Ollama and try again."
        ) from error
    except httpx.TimeoutException as error:
        raise EmbeddingError(f"The embedding model '{name}' was too slow. Try again.") from error
    except ollama.ResponseError as error:
        if error.status_code == 404:
            raise EmbeddingError(f"Ollama does not have the model '{name}'. Run: ollama pull {name}") from error
        raise EmbeddingError(f"The embedding model '{name}' failed (Ollama error {error.status_code}).") from error

    if any(len(vector) != settings.embedding_dimensions for vector in vectors):
        raise EmbeddingError(
            f"The model '{name}' gives vectors of size {len(vectors[0])}, but EMBEDDING_DIMENSIONS is "
            f"{settings.embedding_dimensions}. Check backend/.env."
        )
    return vectors


def embed_chunks(texts: list[str], settings: Settings) -> list[list[float]]:
    return _embed([DOCUMENT_PREFIX + text for text in texts], settings)


def embed_query(text: str, settings: Settings) -> list[float]:
    return _embed([QUERY_PREFIX + text], settings)[0]
