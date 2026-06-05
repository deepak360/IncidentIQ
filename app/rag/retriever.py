"""
Query ChromaDB for similar incidents and runbook-style content.
"""

from __future__ import annotations

import chromadb

from app.rag.ingest import get_client, get_collection
from app.schemas.models import KnowledgeResult, RunbookExcerpt, SimilarIncident

_client: chromadb.ClientAPI | None = None
_collection: chromadb.Collection | None = None


def _get_collection() -> chromadb.Collection:
    global _client, _collection
    if _collection is None:
        _client = get_client()
        _collection = get_collection(_client)
    return _collection


def retrieve(query: str, top_k: int = 5) -> KnowledgeResult:
    collection = _get_collection()

    if collection.count() == 0:
        return KnowledgeResult(
            similar_incidents=[],
            runbook_excerpts=[],
            query_used=query,
        )

    results = collection.query(
        query_texts=[query],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
    )

    similar_incidents: list[SimilarIncident] = []
    runbook_excerpts: list[RunbookExcerpt] = []

    metadatas = results["metadatas"][0] if results["metadatas"] else []
    distances = results["distances"][0] if results["distances"] else []
    documents = results["documents"][0] if results["documents"] else []

    for meta, distance, doc in zip(metadatas, distances, documents):
        # cosine distance → similarity score (1 - distance)
        score = round(max(0.0, 1.0 - distance), 4)

        similar_incidents.append(
            SimilarIncident(
                id=meta.get("id", ""),
                title=meta.get("title", ""),
                resolution=meta.get("resolution", ""),
                similarity_score=score,
            )
        )

        # Also expose as runbook excerpt for grounding
        if score > 0.5:
            runbook_excerpts.append(
                RunbookExcerpt(
                    source=f"Historical incident {meta.get('id', '')}",
                    content=doc,
                    relevance_score=score,
                )
            )

    return KnowledgeResult(
        similar_incidents=similar_incidents,
        runbook_excerpts=runbook_excerpts,
        query_used=query,
    )
