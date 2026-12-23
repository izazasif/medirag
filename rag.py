import json
import math
import random
import threading
import uuid
import chromadb
import ollama
from pypdf import PdfReader
from sentence_transformers import CrossEncoder, SentenceTransformer

LLM_MODEL = "llama3.2:1b"
embedder = SentenceTransformer("all-MiniLM-L6-v2")  # small, fast, 384-dim
# Re-ranker: reads question + chunk together, far more accurate than vector distance alone (~90 MB, CPU-fast).
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L6-v2")
CANDIDATES = 25  # chunks fetched by vector search before re-ranking

client = chromadb.PersistentClient(path="./chroma_db")  # persists to disk
collection = client.get_or_create_collection(
    name="docs", metadata={"hnsw:space": "cosine"}
)
# Suggested questions generated from the documents, one row per question.
suggestion_store = client.get_or_create_collection(
    name="suggestions", metadata={"hnsw:space": "cosine"}
)

# A question whose closest chunk is farther than this is treated as off-topic.
# Measured on sample_company.md: on-topic questions 0.50-0.76, off-topic 0.84+.
MAX_DISTANCE = 0.80
# Re-ranker score below this = unrelated. Measured: answerable questions -3.7 and up, off-topic about -11.
MIN_SCORE = -7.0
FALLBACK_ANSWER = "I couldn't find that in my documents. Here are some topics I can help with:"
UNKNOWN_MARKERS = ("don't know", "do not know", "not in the context", "not mentioned in the context")


class LLMUnavailable(RuntimeError):
    """Ollama is not running, or the model is not pulled."""


def _ask_llm(prompt: str, **kwargs) -> str:
    try:
        resp = ollama.chat(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            keep_alive="1h",
            **kwargs,
        )
    except ConnectionError as e:
        raise LLMUnavailable("Ollama is not running. Start it with 'ollama serve'.") from e
    except ollama.ResponseError as e:
        raise LLMUnavailable(f"Ollama error: {e.error}. Try 'ollama pull {LLM_MODEL}'.") from e
    return resp["message"]["content"]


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
    suggestion_store.delete(where={"source": source})
    _tried.discard(source)
    return len(ids)


# ---------- suggested questions ----------

SUGGESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "topics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"label": {"type": "string"}, "question": {"type": "string"}},
                "required": ["label", "question"],
            },
        }
    },
    "required": ["topics"],
}

# No concrete example topics here: the small model copies them into unrelated documents.
SUGGESTION_PROMPT = """Read the document excerpt below and list 4 questions a reader could ask
that this excerpt clearly answers. Use only topics that appear in the excerpt.
For each one give:
- "label": a short topic name of 1 to 4 words, taken from the excerpt
- "question": the full question, which the excerpt answers

Excerpt:
{text}"""

_gen_lock = threading.Lock()
_tried: set[str] = set()  # sources already processed in this run, so failures are not retried on every request


def _sections(chunks: list[str], parts: int = 3, max_chars: int = 3000) -> list[str]:
    """Split a document into up to `parts` excerpts spread over the whole file."""
    size = math.ceil(len(chunks) / parts)
    return ["\n\n".join(chunks[i:i + size])[:max_chars] for i in range(0, len(chunks), size)]


def _clean(items: list) -> list[dict]:
    out, seen = [], set()
    for it in items:
        if not isinstance(it, dict):
            continue
        label = str(it.get("label", "")).strip().strip(".:-\"'").strip()
        question = str(it.get("question", "")).strip()
        if not label or not question or len(label) > 40 or len(question) > 150:
            continue
        if not question.endswith("?"):
            question += "?"
        label = label[0].upper() + label[1:]
        if label.lower() in seen:
            continue
        seen.add(label.lower())
        out.append({"label": label, "question": question})
    return out


def _generate(source: str) -> int:
    _tried.add(source)
    res = collection.get(where={"source": source}, include=["documents", "metadatas"])
    docs, metas = res["documents"] or [], res["metadatas"] or []
    chunks = [d for _, d in sorted(zip(metas, docs), key=lambda p: int(p[0]["chunk"]))]
    if not chunks:
        return 0

    candidates: list = []
    for text in _sections(chunks):
        raw = _ask_llm(
            SUGGESTION_PROMPT.format(text=text),
            format=SUGGESTION_SCHEMA,
            options={"temperature": 0.2, "num_predict": 400},
        )
        try:
            candidates += json.loads(raw).get("topics", [])
        except (json.JSONDecodeError, AttributeError):
            continue
    items = _clean(candidates)
    if not items:
        return 0

    # Keep only questions the document can really answer, so a clicked chip never ends in "I don't know".
    embs = embedder.encode([it["question"] for it in items]).tolist()
    best = collection.query(query_embeddings=embs, n_results=1, where={"source": source})["distances"] or []
    keep = [(it, e) for it, e, d in zip(items, embs, best) if d and d[0] <= MAX_DISTANCE]

    suggestion_store.delete(where={"source": source})
    if keep:
        suggestion_store.add(
            ids=[str(uuid.uuid4()) for _ in keep],
            documents=[it["question"] for it, _ in keep],
            embeddings=[e for _, e in keep],
            metadatas=[{"source": source, "label": it["label"]} for it, _ in keep],
        )
    return len(keep)


def generate_suggestions(source: str) -> int:
    """(Re)build the suggested questions for one document. Called after an upload."""
    with _gen_lock:
        return _generate(source)


def ensure_suggestions() -> None:
    """Build suggestions for documents indexed before this feature existed. Skips if a build is running."""
    if not _gen_lock.acquire(blocking=False):
        return
    try:
        have = {str(m["source"]) for m in suggestion_store.get(include=["metadatas"])["metadatas"] or []}
        for s in list_sources():
            if s["source"] not in have and s["source"] not in _tried:
                _generate(s["source"])
    finally:
        _gen_lock.release()


def suggest(question: str | None = None, n: int = 4) -> list[dict]:
    """Suggested questions: the ones closest to `question`, or a random mix when no question is given."""
    try:
        ensure_suggestions()
    except LLMUnavailable:
        pass  # show whatever is already stored
    total = suggestion_store.count()
    if total == 0:
        return []
    if question:
        res = suggestion_store.query(
            query_embeddings=embedder.encode([question]).tolist(), n_results=min(n, total)
        )
        pairs = list(zip((res["documents"] or [[]])[0], (res["metadatas"] or [[]])[0]))
    else:
        res = suggestion_store.get(include=["documents", "metadatas"])
        pairs = random.sample(list(zip(res["documents"] or [], res["metadatas"] or [])), min(n, total))
    return [{"label": str(m["label"]), "question": d} for d, m in pairs]


def _relevance(score: float) -> int:
    """Re-ranker score -> 0-100 %. Measured: answerable questions -4..7, off-topic about -11."""
    return round(100 / (1 + math.exp(-(score + 3) / 2)))


def _candidates(question: str, n: int = CANDIDATES) -> list[dict]:
    """Vector search for n chunks, then re-rank them with the cross-encoder (best first)."""
    count = collection.count()
    if count == 0:
        return []
    q_emb = embedder.encode([question]).tolist()
    res = collection.query(query_embeddings=q_emb, n_results=min(n, count))
    docs, metas, dists = res["documents"], res["metadatas"], res["distances"]
    if docs is None or metas is None or dists is None:
        return []
    hits = [
        {"text": doc, "source": str(meta["source"]), "distance": round(dist, 4)}
        for doc, meta, dist in zip(docs[0], metas[0], dists[0])
    ]
    scores = reranker.predict([(question, h["text"]) for h in hits])
    for h, sc in zip(hits, scores):
        h["score"] = round(float(sc), 3)
        h["relevance"] = _relevance(float(sc))
    return sorted(hits, key=lambda h: -h["score"])


def retrieve(question: str, k: int = 5) -> list[dict]:
    return _candidates(question)[:k]


def _confidence(candidates: list[dict]) -> dict:
    """Confidence of the answer, plus how well each indexed document matched the question."""
    best = candidates[0]["relevance"]
    level = "High" if best >= 80 else "Medium" if best >= 50 else "Low"
    per_doc: dict[str, int] = {}
    for h in candidates:  # sorted best first, so the first hit per source is its best
        per_doc.setdefault(h["source"], h["relevance"])
    return {
        "level": level,
        "percent": best,
        "documents": [{"source": s, "percent": p} for s, p in per_doc.items()],
    }


def _fallback(question: str) -> dict:
    suggestions = suggest(question)
    text = FALLBACK_ANSWER if suggestions else "I don't know based on the provided documents."
    return {"answer": text, "sources": [], "unknown": True, "suggestions": suggestions}


def _is_unknown(text: str) -> bool:
    t = text.lower().replace("\u2019", "'").strip()
    if "not_found" in t:
        return True
    # A refusal phrase inside a longer answer is usually a partial answer: keep it.
    return any(t.startswith(m) or (m in t and len(t) < 160) for m in UNKNOWN_MARKERS)


ANSWER_PROMPT = """Here are excerpts from documents:

{context}

Using these excerpts, answer this question in 1-3 sentences, quoting exact names, numbers and dates: {question}
If the excerpts contain nothing related, reply exactly: NOT_FOUND"""


def answer(question: str, k: int = 5) -> dict:
    candidates = _candidates(question)
    if not candidates:
        return {"answer": "No documents indexed yet.", "sources": [], "unknown": True, "suggestions": []}
    best = candidates[0]
    if best["distance"] > MAX_DISTANCE or best["score"] < MIN_SCORE:
        return _fallback(question)  # off-topic: skip the LLM entirely

    # Best k chunks, without ones that are clearly unrelated (they confuse a small model).
    hits = [h for h in candidates[:max(k, 1)] if h["score"] >= MIN_SCORE] or [best]
    context = "\n\n".join(f"[{i}] (from {h['source']})\n{h['text']}" for i, h in enumerate(hits, 1))
    text = _ask_llm(
        ANSWER_PROMPT.format(context=context, question=question),
        options={"num_predict": 200, "temperature": 0.1},  # short, steady answers
    )
    if _is_unknown(text):
        return _fallback(question)
    return {
        "answer": text.strip(),
        "sources": hits,
        "unknown": False,
        "suggestions": [],
        "confidence": _confidence(candidates),
    }
