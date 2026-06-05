"""
Ingest incidents from data/incidents.json into ChromaDB.
Skips re-ingestion if collection already has documents.
Run: python -m app.rag.ingest
"""

import json
import sys
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from app.config import settings

COLLECTION_NAME = "incidents"
DATA_PATH = Path("data/incidents.json")


def get_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=settings.chroma_db_path)


def get_collection(client: chromadb.ClientAPI) -> chromadb.Collection:
    embedding_fn = SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn,
        metadata={"hnsw:space": "cosine"},
    )


def ingest() -> int:
    if not DATA_PATH.exists():
        print(f"ERROR: {DATA_PATH} not found. Run generate_data.py first.", file=sys.stderr)
        sys.exit(1)

    client = get_client()
    collection = get_collection(client)

    existing = collection.count()
    if existing > 0:
        print(f"Collection already has {existing} docs. Skipping re-ingest.")
        return existing

    incidents = json.loads(DATA_PATH.read_text())

    ids, documents, metadatas = [], [], []
    for inc in incidents:
        doc_text = (
            f"Title: {inc['title']}\n"
            f"Description: {inc['description']}\n"
            f"Resolution: {inc['resolution']}"
        )
        ids.append(inc["id"])
        documents.append(doc_text)
        metadatas.append(
            {
                "id": inc["id"],
                "title": inc["title"],
                "severity": inc["severity"],
                "category": inc["category"],
                "resolution": inc["resolution"],
                "resolved_at": inc.get("resolved_at", ""),
            }
        )

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    print(f"Ingested {len(ids)} incidents into ChromaDB at {settings.chroma_db_path}")
    return len(ids)


if __name__ == "__main__":
    ingest()
