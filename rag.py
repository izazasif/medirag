import uuid
import chromadb
import ollama
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

LLM_MODEL = "llama3.2:1b"
embedder = SentenceTransformer("all-MiniLM-L6-v2")  # small, fast, 384-dim

client = chromadb.PersistentClient(path="./chroma_db")  # persists to disk
collection = client.get_or_create_collection(
    name="docs", metadata={"hnsw:space": "cosine"}
)


def extract_text(path: str) -> str:
    if path.lower().endswith(".pdf"):
        reader = PdfReader(path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    with open(path, encoding="utf-8", errors="ignore") as f:
        return f.read()

def name_exact(name: str) -> str:
    return name.strip()

def chunk_text(text: str, size: int = 800, overlap: int = 150) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start:start + size])
        start += size - overlap
    return [c.strip() for c in chunks if c.strip()]


def add_document(path: str, source: str) -> int:
    chunks = chunk_text(extract_text(path))
    if not chunks:
        return 0
    embeddings = embedder.encode(chunks).tolist()
    collection.add(
        ids=[str(uuid.uuid4()) for _ in chunks],
        documents=chunks,
        embeddings=embeddings,
        metadatas=[{"source": source, "chunk": i} for i in range(len(chunks))],
    )
    return len(chunks)


def all_rows() -> list[dict]:
    res = collection.get(include=["documents", "metadatas", "embeddings"])
    docs, metas, embs = res["documents"], res["metadatas"], res["embeddings"]
    if docs is None or metas is None or embs is None:
        return []
    rows = [
        {
            "id": id_,
            "source": meta["source"],
            "chunk": meta["chunk"],
            "text": doc,
            "embedding_preview": [round(float(x), 4) for x in emb[:5]],
            "embedding_dims": len(emb),
        }
        for id_, doc, meta, emb in zip(res["ids"], docs, metas, embs)
    ]
    return sorted(rows, key=lambda r: (str(r["source"]), int(r["chunk"])))


def list_sources() -> list[dict]:
    res = collection.get(include=["metadatas"])
    counts: dict[str, int] = {}
    for meta in res["metadatas"] or []:
        src = str(meta["source"])
        counts[src] = counts.get(src, 0) + 1
    return [{"source": s, "chunks": n} for s, n in sorted(counts.items())]


def delete_source(source: str) -> int:
    ids = collection.get(where={"source": source})["ids"]
    if ids:
        collection.delete(ids=ids)
    return len(ids)


def retrieve(question: str, k: int = 4) -> list[dict]:
    count = collection.count()
    if count == 0:
        return []
    q_emb = embedder.encode([question]).tolist()
    res = collection.query(query_embeddings=q_emb, n_results=min(k, count))
    docs, metas, dists = res["documents"], res["metadatas"], res["distances"]
    if docs is None or metas is None or dists is None:
        return []
    return [
        {"text": doc, "source": meta["source"], "distance": round(dist, 4)}
        for doc, meta, dist in zip(docs[0], metas[0], dists[0])
    ]


def answer(question: str, k: int = 4) -> dict:
    hits = retrieve(question, k)
    if not hits:
        return {"answer": "No documents indexed yet.", "sources": []}

    context = "\n\n---\n\n".join(f"[{h['source']}]\n{h['text']}" for h in hits)
    prompt = f"""Answer the question using ONLY the context below.
If the answer is not in the context, say "I don't know based on the provided documents."

Context:
{context}

Question: {question}
Answer:"""

    resp = ollama.chat(
    model=LLM_MODEL,
    messages=[{"role": "user", "content": prompt}],
    keep_alive="1h",
    options={"num_predict": 200},   # 3. limit answer length
    )
    return {"answer": resp["message"]["content"], "sources": hits}