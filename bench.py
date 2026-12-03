"""Measure chat speed. Run while the server is up:

    python bench.py            # 3 questions, streaming endpoint
    python bench.py --runs 5   # more questions for a steadier average

Reports, per question:
  first word = how long the user stares at "thinking" (what users feel most)
  total      = time until the full answer is done
plus the server-side breakdown (prompt reading vs answer writing).
Uses only the standard library, so any Python works.
"""
import argparse
import json
import statistics
import time
import urllib.request

QUESTIONS = [
    "What services does the company offer?",
    "Who should I contact for support?",
    "Summarize the key points in the documents.",
    "What are the opening hours?",
    "Where is the company located?",
]


def ask_stream(url: str, question: str) -> dict:
    req = urllib.request.Request(
        url + "/ask/stream",
        data=json.dumps({"question": question}).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    first = None
    stats = {}
    with urllib.request.urlopen(req, timeout=600) as resp:
        for line in resp:
            ev = json.loads(line)
            if ev["type"] == "token" and first is None:
                first = time.perf_counter() - t0
            elif ev["type"] == "done":
                stats = ev.get("stats", {})
    return {"first": first or 0.0, "total": time.perf_counter() - t0, "stats": stats}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--runs", type=int, default=3)
    args = p.parse_args()

    firsts, totals = [], []
    for i in range(args.runs):
        q = QUESTIONS[i % len(QUESTIONS)]
        r = ask_stream(args.url, q)
        s = r["stats"]
        firsts.append(r["first"])
        totals.append(r["total"])
        print(
            f"{i + 1}. first word {r['first']:5.1f}s | total {r['total']:5.1f}s | "
            f"prompt {s.get('prompt_tokens', '?')} tok/{s.get('prompt_s', '?')}s | "
            f"answer {s.get('answer_tokens', '?')} tok/{s.get('answer_s', '?')}s | "
            f"load {s.get('load_s', '?')}s  <- {q}"
        )
    print(f"\nAVERAGE  first word {statistics.mean(firsts):.1f}s | total {statistics.mean(totals):.1f}s")


if __name__ == "__main__":
    main()
