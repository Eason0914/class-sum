"""Retrieve from a DeepTutor knowledge base, to verify a lesson note got indexed.

Run with DeepTutor's own venv python:
  <deeptutor.python from config/subjects.json> kb_search.py <kb_name> "<query>" [--expect <filename-substring>]

Prints the top source files and exits 0 if --expect matched one of them (or no --expect given),
exit 1 if not found, exit 2 on error.
"""
import argparse
import asyncio
import json
import os
import sys

from pathlib import Path

_cfg = Path(__file__).resolve().parent.parent / "config" / "subjects.json"
if _cfg.is_file():
    _home = json.loads(_cfg.read_text(encoding="utf-8")).get("deeptutor", {}).get("home")
    if _home:
        os.environ.setdefault("DEEPTUTOR_HOME", _home)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kb")
    ap.add_argument("query")
    ap.add_argument("--expect", default="")
    a = ap.parse_args()
    try:
        from deeptutor.services.rag.service import RAGService

        res = await RAGService().search(a.query, a.kb, rewrite=False)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 2
    sources = res.get("sources") or []
    names = []
    for s in sources:
        if isinstance(s, dict):
            names.append(str(s.get("file_name") or s.get("source") or s.get("title") or s.get("file_path") or s)[:200])
        else:
            names.append(str(s)[:200])
    blob = json.dumps(res, ensure_ascii=False, default=str)
    hit = (not a.expect) or (a.expect.lower() in blob.lower())
    print(json.dumps({"ok": hit, "kb": a.kb, "query": a.query, "sources": names[:8],
                      "error": res.get("error_type")}, ensure_ascii=False, indent=1))
    return 0 if hit else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
