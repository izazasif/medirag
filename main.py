import html
import os
import shutil
import tempfile
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from ollama import delete
from pydantic import BaseModel
import rag

app = FastAPI(title="Simple RAG API")
ALLOWED = {".pdf", ".txt", ".md"}


class Question(BaseModel):
    question: str
    k: int = 4


@app.post("/upload")
def upload(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "Uploaded file has no filename")
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"Supported types: {', '.join(ALLOWED)}")

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name
    try:
        n = rag.add_document(tmp_path, file.filename)
    finally:
        os.remove(tmp_path)
    return {"file": file.filename, "chunks_added": n}


@app.post("/ask")
def ask(q: Question):
    return rag.answer(q.question, q.k)

@app.get("/name_print")
def name_print(name: str):
    return {"name": name}

@app.get("/stats")
def stats():
    return {"chunks_indexed": rag.collection.count()}



DOCTOR_NAME = "Izaz"

@app.get("/doctor")
def doctor():
    return {"name": DOCTOR_NAME}


@app.get("/sources")
def sources():
    return {"sources": rag.list_sources()}

# delete pdf or file 
@app.delete("/sources/{source:path}")
def delete_source(source: str):
    n = rag.delete_source(source)
    if n == 0:
        raise HTTPException(404, f"No chunks found for '{source}'")
    return {"source": source, "chunks_deleted": n}

# shoowing all databse value 
@app.get("/db")
def view_db():
    rows = rag.all_rows()
    return {"total_rows": len(rows), "rows": rows}

# shoowing all databse value 
@app.get("/db/view", response_class=HTMLResponse)
def view_db_table():
    rows = rag.all_rows()
    body = "".join(
        f"<tr><td>{i}</td><td>{html.escape(r['source'])}</td><td>{r['chunk']}</td>"
        f"<td class='id'>{r['id']}</td><td><pre>{html.escape(r['text'])}</pre></td>"
        f"<td class='id'>{r['embedding_preview']} … ({r['embedding_dims']} dims)</td></tr>"
        for i, r in enumerate(rows, 1)
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>RAG Database</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f6f7f9; color: #222; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; }}
  th, td {{ border: 1px solid #ddd; padding: 8px; vertical-align: top; text-align: left; }}
  th {{ background: #2d3748; color: #fff; position: sticky; top: 0; }}
  tr:nth-child(even) td {{ background: #fafafa; }}
  pre {{ white-space: pre-wrap; margin: 0; font-family: inherit; max-width: 700px; }}
  .id {{ font-family: monospace; font-size: 12px; color: #666; }}
</style></head>
<body>
<h2>ChromaDB collection "docs": {len(rows)} rows</h2>
<table>
<tr><th>#</th><th>Source</th><th>Chunk</th><th>ID</th><th>Text</th><th>Embedding</th></tr>
{body or '<tr><td colspan="6">No rows yet. Upload a file first.</td></tr>'}
</table>
</body></html>"""