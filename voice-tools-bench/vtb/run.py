import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .data import load_cases, request_for

RETRY = {408, 429, 500, 502, 503, 504, 529}


def open_stream(url, key, body, attempts=5):
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    for attempt in range(attempts):
        started = time.perf_counter()
        try:
            request = urllib.request.Request(url, json.dumps(body).encode(), headers)
            return urllib.request.urlopen(request, timeout=120), started
        except urllib.error.HTTPError as e:
            if e.code not in RETRY or attempt == attempts - 1:
                raise RuntimeError(f"{e.code} from {url}: {e.read().decode(errors='replace')[:300]}") from None
        time.sleep(2**attempt)


def ask(url, key, body):
    """Stream one answer. The clock stops at the first word or tool call, not at an empty first chunk."""
    response, started = open_stream(url, key, body)
    text, calls, first, finish, other = "", {}, None, None, ""
    with response:
        for line in response:
            line = line.decode().strip()
            if not line.startswith("data:"):
                other += line
                continue
            if line[5:].strip() == "[DONE]":
                continue
            chunk = json.loads(line[5:])
            if chunk.get("error"):
                raise RuntimeError(f"error from {url}: {json.dumps(chunk['error'])[:300]}")
            if not chunk.get("choices"):
                continue
            finish = chunk["choices"][0].get("finish_reason") or finish
            delta = chunk["choices"][0].get("delta") or {}
            if first is None and (delta.get("content") or delta.get("tool_calls")):
                first = time.perf_counter() - started
            text += delta.get("content") or ""
            for part in delta.get("tool_calls") or []:
                call = calls.setdefault(part.get("index", 0), {"name": "", "arguments": ""})
                function = part.get("function") or {}
                call["name"] += function.get("name") or ""
                call["arguments"] += function.get("arguments") or ""
    if not finish:
        raise RuntimeError(f"no complete answer from {url}: {(other or text)[:300] or 'the stream was empty'}")
    return {
        "tool_calls": list(calls.values()),
        "text": text,
        "finish_reason": finish,
        "first_token_ms": round(first * 1000) if first else None,
    }


def run(model, base_url, out, tries=1, workers=4, extra=None, agent=None):
    cases = [c for c in load_cases().values() if agent in (None, c["agent"])]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {(r["id"], r["try"]) for r in map(json.loads, out.read_text("utf-8").splitlines())}
    todo = [(c, n) for n in range(1, tries + 1) for c in cases if (c["id"], n) not in done]
    print(f"{len(todo)} requests to {model}, {len(done)} already in {out}")

    url = base_url.rstrip("/") + "/chat/completions"
    key = os.environ.get("API_KEY", "none")

    def work(case, n):
        body = {"model": model, "stream": True, **request_for(case), **(extra or {})}
        return {"id": case["id"], "try": n, **ask(url, key, body)}

    with out.open("a", encoding="utf-8") as f, ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(work, *item) for item in todo]
        try:
            for job in as_completed(jobs):
                f.write(json.dumps(job.result()) + "\n")
                f.flush()
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
