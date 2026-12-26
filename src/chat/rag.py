"""RAG index: invoice text -> embeddings -> Qdrant (REST API) -> search."""
import asyncio
import hashlib
import logging
import os
import re
import time
import uuid

import httpx
from langchain_openai import OpenAIEmbeddings
from prometheus_client import Counter, Gauge, Histogram

from chat.invoices import normalize, to_chunks
from core.config import collection_images

logger = logging.getLogger(__name__)

RETRIEVAL_TOTAL = Counter("rag_retrieval_total", "RAG searches", labelnames=("result",))
RETRIEVAL_SECONDS = Histogram("rag_retrieval_duration_seconds", "Embed the question and search")
SYNC_TOTAL = Counter("rag_sync_total", "Full index syncs", labelnames=("status",))
LAST_SYNC = Gauge("rag_last_successful_sync_timestamp_seconds", "Use time() minus this as index age")


def enabled() -> bool:
    return bool(os.getenv("QDRANT_URL"))


def _embedding_model() -> str:
    return os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")


def _collection() -> str:
    # One collection per embedding model, because vectors from different models can't be mixed
    return "invoices_" + re.sub(r"[^A-Za-z0-9_-]", "_", _embedding_model())


def _embeddings() -> OpenAIEmbeddings:
    # check_embedding_ctx_length=False sends plain text, which other providers also accept
    return OpenAIEmbeddings(model=_embedding_model(), check_embedding_ctx_length=False, timeout=30)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=os.environ["QDRANT_URL"], timeout=30)


def _user_filter(user_id: str) -> dict:
    return {"must": [{"key": "user_id", "match": {"value": user_id}}]}


async def _indexed_points(client: httpx.AsyncClient, query_filter=None) -> dict:
    """Return {point id: payload} of what is already in the collection."""
    points, offset = {}, None
    while True:
        body = {"limit": 500, "with_payload": ["user_id", "hash"], "with_vector": False}
        if query_filter:
            body["filter"] = query_filter
        if offset:
            body["offset"] = offset
        response = await client.post(f"/collections/{_collection()}/points/scroll", json=body)
        if response.status_code == 404:  # nothing indexed yet
            return points
        response.raise_for_status()
        result = response.json()["result"]
        points.update({point["id"]: point["payload"] for point in result["points"]})
        offset = result.get("next_page_offset")
        if not offset:
            return points


async def sync_user(user_id: str) -> int:
    """Make the index match MongoDB. Safe to run repeatedly: only changes are embedded."""
    documents = await collection_images.find(
        {"user_id": user_id}, {"filename": 1, "processing_result": 1}
    ).to_list(length=None)

    wanted = {}
    for record in normalize(documents):
        for number, text in enumerate(to_chunks(record)):
            key = f"{user_id}/{record['filename']}/{record['invoice_number']}/{number}"
            wanted[str(uuid.uuid5(uuid.NAMESPACE_URL, key))] = {
                "user_id": user_id,
                "filename": record["filename"],
                "text": text,
                "hash": hashlib.sha256(text.encode()).hexdigest(),
            }

    async with _client() as client:
        existing = await _indexed_points(client, _user_filter(user_id))
        changed = [i for i, p in wanted.items() if existing.get(i, {}).get("hash") != p["hash"]]
        removed = [i for i in existing if i not in wanted]
        path = f"/collections/{_collection()}"

        for start in range(0, len(changed), 100):
            batch = changed[start:start + 100]
            vectors = await _embeddings().aembed_documents([wanted[i]["text"] for i in batch])
            if (await client.get(path)).status_code == 404:
                created = await client.put(path, json={"vectors": {"size": len(vectors[0]), "distance": "Cosine"}})
                if created.status_code != 409:  # another sync may have created it first
                    created.raise_for_status()
            points = [{"id": i, "vector": v, "payload": wanted[i]} for i, v in zip(batch, vectors)]
            (await client.put(f"{path}/points?wait=true", json={"points": points})).raise_for_status()

        if removed:
            (await client.post(f"{path}/points/delete?wait=true", json={"points": removed})).raise_for_status()

    return len(changed)


async def sync_all() -> None:
    users = set(await collection_images.distinct("user_id"))
    async with _client() as client:
        # Include users only present in the index, so deleted invoices are removed
        users.update(payload["user_id"] for payload in (await _indexed_points(client)).values())
    for user_id in users:
        changed = await sync_user(user_id)
        if changed:
            logger.info("RAG sync embedded %s changed chunks", changed)


async def sync_forever() -> None:
    interval = int(os.getenv("RAG_SYNC_SECONDS", "300"))
    while True:
        try:
            await sync_all()
            SYNC_TOTAL.labels(status="success").inc()
            LAST_SYNC.set(time.time())
        except Exception:
            SYNC_TOTAL.labels(status="error").inc()
            logger.exception("RAG sync failed; the index may be stale")
        await asyncio.sleep(interval)


async def search(user_id: str, query: str, limit: int = 5) -> list[dict]:
    """Return the user's most similar chunks above the minimum score."""
    with RETRIEVAL_SECONDS.time():
        try:
            vector = await _embeddings().aembed_query(query)
            async with _client() as client:
                response = await client.post(
                    f"/collections/{_collection()}/points/query",
                    json={
                        "query": vector,
                        "filter": _user_filter(user_id),
                        "limit": limit,
                        "score_threshold": float(os.getenv("RAG_MIN_SCORE", "0.2")),
                        "with_payload": True,
                    },
                )
            points = [] if response.status_code == 404 else response.raise_for_status().json()["result"]["points"]
        except Exception:
            RETRIEVAL_TOTAL.labels(result="error").inc()
            raise
    RETRIEVAL_TOTAL.labels(result="hit" if points else "empty").inc()
    return [
        {"filename": p["payload"]["filename"], "score": round(p["score"], 3), "text": p["payload"]["text"]}
        for p in points
    ]
