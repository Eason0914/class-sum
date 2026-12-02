"""class-sum: sync lesson notes into DeepTutor knowledge bases (stdlib only).

Usage (any python 3.9+; DeepTutor's venv python is fine):
  sync_kb.py status                         # is DeepTutor up? list KBs + subject mapping
  sync_kb.py sync <subject> [--expect NAME --query Q]
                                            # link subject folder if needed, incremental sync,
                                            # wait for indexing, then verify retrieval
  sync_kb.py create-kb <subject> <kb_name>  # create empty KB, link folder, record in subjects.json
  sync_kb.py flush                          # retry everything in pending.json

Exit codes: 0 ok · 1 failed (queued in pending.json) · 3 subject has no KB yet · 4 bad args
Every command prints one JSON object on the last line of stdout.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
CFG_PATH = SKILL / "config" / "subjects.json"
PENDING = SKILL / "pending.json"
if not CFG_PATH.is_file():
    print(json.dumps({"ok": False, "error": "缺少 config/subjects.json：请复制 config/subjects.example.json 为 subjects.json 并填好自己的路径"}, ensure_ascii=False))
    sys.exit(4)
CFG = json.loads(CFG_PATH.read_text(encoding="utf-8"))
DT = CFG["deeptutor"]
BASE = DT["base_url"].rstrip("/")


def out(obj: dict, code: int = 0):
    print(json.dumps(obj, ensure_ascii=False))
    sys.exit(code)


def http(method: str, path: str, body: dict | None = None, form: dict | None = None, timeout=30):
    url = BASE + path
    headers, data = {}, None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif form is not None:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in form.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n')
        data = ("".join(parts) + f"--{boundary}--\r\n").encode("utf-8")
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def server_up() -> bool:
    try:
        http("GET", "/api/knowledge-bases", timeout=5)
        return True
    except Exception:
        return False


def ensure_server() -> None:
    if server_up():
        return
    app = Path(DT.get("app", ""))
    if app.is_file():  # the user normally runs DeepTutor through its desktop app
        subprocess.Popen([str(app)], cwd=str(app.parent))
    else:
        subprocess.Popen([DT["cli"], "start", "--home", DT["home"], "--detach", "--no-browser"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(45):
        time.sleep(2)
        if server_up():
            return
    raise RuntimeError("DeepTutor 未运行，自动启动 90 秒后仍连不上 " + BASE)


def subject(key: str) -> dict:
    s = CFG["subjects"].get(key)
    if not s:
        out({"ok": False, "error": f"未知科目 {key}", "known": list(CFG["subjects"])}, 4)
    return s


def folder_of(s: dict) -> Path:
    return Path(CFG["materials_root"]) / s["folder"]


def ensure_link(kb: str, folder: Path) -> str:
    links = http("GET", f"/api/knowledge-bases/{kb}/linked-folders")
    for f in links:
        if os.path.normcase(os.path.normpath(f["path"])) == os.path.normcase(os.path.normpath(str(folder))):
            return f["id"]
    info = http("POST", f"/api/knowledge-bases/{kb}/link-folder", body={"folder_path": str(folder)})
    return info["id"]


def wait_task(kb: str, task_id: str | None, limit_s=900) -> dict:
    if not task_id:
        return {"stage": "completed", "message": "没有新增或改动的文件"}
    t0 = time.time()
    last = {}
    while time.time() - t0 < limit_s:
        try:
            last = http("GET", f"/api/knowledge-bases/{kb}/progress")
        except Exception:
            last = {}
        if last.get("task_id") == task_id and last.get("stage") in ("completed", "error", "failed"):
            return last
        time.sleep(3)
    return {"stage": "timeout", "message": f"索引超过 {limit_s}s 未完成", **last}


def verify(kb: str, query: str, expect: str) -> dict:
    script = Path(__file__).with_name("kb_search.py")
    try:
        p = subprocess.run([DT["python"], "-I", str(script), kb, query, "--expect", expect],
                           capture_output=True, text=True, encoding="utf-8", timeout=180)
        js = json.loads(p.stdout[p.stdout.index("{"):]) if "{" in p.stdout else {"stderr": p.stderr[-500:]}
        js["ok"] = p.returncode == 0
        return js
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


def queue_pending(entry: dict) -> None:
    items = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
    items = [i for i in items if i.get("subject") != entry.get("subject")]  # one per subject is enough
    items.append(entry)
    PENDING.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def clear_pending(key: str) -> None:
    if PENDING.exists():
        items = [i for i in json.loads(PENDING.read_text(encoding="utf-8")) if i.get("subject") != key]
        PENDING.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def do_sync(key: str, expect: str = "", query: str = "") -> tuple[dict, int]:
    s = subject(key)
    if not s.get("kb"):
        return {"ok": False, "need_kb": True, "subject": key, "folder": str(folder_of(s)),
                "message": "该科目还没有 DeepTutor 知识库，先问用户是否新建"}, 3
    try:
        ensure_server()
        kb = s["kb"]
        fid = ensure_link(kb, folder_of(s))
        r = http("POST", f"/api/knowledge-bases/{kb}/sync-folder/{fid}", timeout=60)
        prog = wait_task(kb, r.get("task_id"))
        if prog.get("stage") != "completed":
            raise RuntimeError(f"索引未完成: {prog.get('stage')} {prog.get('message')}")
        res = {"ok": True, "subject": key, "kb": kb, "synced_files": r.get("file_count", 0),
               "index": prog.get("message")}
        if query:
            v = verify(kb, query, expect)
            res["verify"] = v
            res["ok"] = bool(v.get("ok"))
        if res["ok"]:
            clear_pending(key)
            return res, 0
        raise RuntimeError("检索验证没有找到本节笔记: " + json.dumps(res.get("verify"), ensure_ascii=False))
    except Exception as e:  # noqa: BLE001
        queue_pending({"subject": key, "expect": expect, "query": query,
                       "error": str(e), "at": datetime.now().isoformat(timespec="seconds")})
        return {"ok": False, "subject": key, "error": str(e), "queued": True}, 1


def main(argv: list[str]) -> None:
    if not argv:
        out({"ok": False, "error": __doc__}, 4)
    cmd = argv[0]
    opts = {}
    rest = []
    it = iter(argv[1:])
    for a in it:
        if a.startswith("--"):
            opts[a[2:]] = next(it, "")
        else:
            rest.append(a)

    if cmd == "status":
        up = server_up()
        kbs = [k["name"] for k in http("GET", "/api/knowledge-bases")] if up else []
        pend = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
        out({"ok": True, "server_up": up, "kbs": kbs, "pending": pend,
             "subjects": {k: v.get("kb") for k, v in CFG["subjects"].items()}})

    if cmd == "sync" and rest:
        res, code = do_sync(rest[0], opts.get("expect", ""), opts.get("query", ""))
        out(res, code)

    if cmd == "create-kb" and len(rest) == 2:
        key, name = rest
        s = subject(key)
        try:
            ensure_server()
            existing = [k["name"] for k in http("GET", "/api/knowledge-bases")]
            if name not in existing:
                http("POST", "/api/knowledge-bases", form={"name": name, "rag_provider": "llamaindex"}, timeout=60)
            fid = ensure_link(name, folder_of(s))
        except Exception as e:  # noqa: BLE001
            out({"ok": False, "error": str(e)}, 1)
        CFG["subjects"][key]["kb"] = name
        CFG_PATH.write_text(json.dumps(CFG, ensure_ascii=False, indent=2), encoding="utf-8")
        out({"ok": True, "subject": key, "kb": name, "linked_folder": str(folder_of(s)), "folder_id": fid})

    if cmd == "flush":
        items = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
        results = [do_sync(i["subject"], i.get("expect", ""), i.get("query", ""))[0] for i in items]
        out({"ok": all(r.get("ok") for r in results), "results": results}, 0 if all(r.get("ok") for r in results) else 1)

    out({"ok": False, "error": "bad args", "usage": __doc__}, 4)


if __name__ == "__main__":
    main(sys.argv[1:])
