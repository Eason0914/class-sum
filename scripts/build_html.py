"""Fill templates/lesson.html with a lesson JSON file, rebuild index.html, and optionally open in browser.

Usage:
  python build_html.py <lesson.json> <out.html> [--open] [--no-index]
  python build_html.py --rebuild-index [--open]

Validates the fields the template needs and escapes "</" so viz_html scripts
cannot close the data <script> block early.
Prints one JSON object on the last line of stdout.
"""
from __future__ import annotations

import argparse
import ctypes
import html
import json
import os
import sys
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "templates" / "lesson.html"
INDEX_TEMPLATE = SKILL / "templates" / "index.html"
CFG_PATH = SKILL / "config" / "subjects.json"


def html_root(fallback: Path | None = None) -> Path:
    if CFG_PATH.is_file():
        cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
        if cfg.get("html_root"):
            return Path(cfg["html_root"])
    return fallback or Path.cwd()


def open_in_browser(path: Path) -> tuple[bool, str | None]:
    abs_path = path.resolve()
    try:
        if sys.platform == "win32":
            # In isolated/non-interactive desktops (e.g. sandboxed agent shells),
            # GetForegroundWindow() is 0 and launched browsers would appear only on
            # a hidden desktop. Skip spawning an invisible browser and report cleanly.
            if ctypes.windll.user32.GetForegroundWindow() == 0:
                return False, "isolated_desktop"
            os.startfile(str(abs_path))
            return True, None
        ok = bool(webbrowser.open(abs_path.as_uri()))
        return ok, (None if ok else "webbrowser_failed")
    except Exception as e:
        return False, str(e)


def rebuild_index(root: Path) -> tuple[Path, int]:
    lessons = []
    if root.exists():
        for jpath in root.rglob("*.lesson.json"):
            hpath = jpath.with_name(jpath.name[: -len(".lesson.json")] + ".html")
            if not hpath.is_file():
                continue
            try:
                data = json.loads(jpath.read_text(encoding="utf-8"))
            except Exception:
                continue
            rel = hpath.relative_to(root).as_posix()
            href = "/".join(urllib.parse.quote(part) for part in rel.split("/"))
            sections = data.get("sections") or []
            quiz_count = sum(len(s.get("quiz") or []) for s in sections)
            checklist_count = sum(len(s.get("checklist") or []) for s in sections)
            has_viz = any(bool(s.get("viz_html")) for s in sections)
            subject = str(data.get("subject") or jpath.parent.name)
            date = str(data.get("date") or "")
            title = str(data.get("title") or hpath.stem)
            lessons.append({
                "subject": subject,
                "title": title,
                "date": date,
                "lang": data.get("lang") or "zh",
                "summary": data.get("summary") or "",
                "key_points": (data.get("key_points") or [])[:4],
                "section_count": len(sections),
                "quiz_count": quiz_count,
                "checklist_count": checklist_count,
                "has_viz": has_viz,
                "href": href,
                "storage_key": f"class-sum:{subject}:{date}:{title}",
                "_mtime": hpath.stat().st_mtime,
            })

    lessons.sort(key=lambda x: (x["date"], x["_mtime"]), reverse=True)
    for item in lessons:
        item.pop("_mtime", None)

    index_payload = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "lessons": lessons,
    }
    payload_str = json.dumps(index_payload, ensure_ascii=False, indent=1).replace("</", "<\\/")
    tpl = INDEX_TEMPLATE.read_text(encoding="utf-8")
    out_path = root / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(tpl.replace("{{INDEX_JSON}}", payload_str), encoding="utf-8")
    return out_path, len(lessons)


def build_lesson(src: Path, dst: Path) -> None:
    data = json.loads(src.read_text(encoding="utf-8"))
    problems = []
    for k in ("subject", "title", "date", "sections"):
        if not data.get(k):
            problems.append(f"缺少字段 {k}")
    for i, s in enumerate(data.get("sections", [])):
        for j, q in enumerate(s.get("quiz", []) or []):
            if q.get("type") not in ("choice", "fill"):
                problems.append(f"sections[{i}].quiz[{j}].type 必须是 choice 或 fill")
            if q.get("type") == "choice":
                opts = q.get("options") or []
                ans = q.get("answer") if isinstance(q.get("answer"), list) else [q.get("answer")]
                if not opts or any(not isinstance(a, int) or a < 0 or a >= len(opts) for a in ans):
                    problems.append(f"sections[{i}].quiz[{j}] 选择题答案下标越界或 options 为空")
    if problems:
        print(json.dumps({"ok": False, "errors": problems}, ensure_ascii=False))
        sys.exit(1)
    payload = json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")
    tpl = TEMPLATE.read_text(encoding="utf-8")
    out = tpl.replace("{{LESSON_JSON}}", payload).replace("{{TITLE}}", html.escape(data["title"]))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(out, encoding="utf-8")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description="Build class-sum interactive lesson HTML and catalog index.")
    ap.add_argument("src", nargs="?", help="Path to lesson.json")
    ap.add_argument("dst", nargs="?", help="Path to output .html")
    ap.add_argument("--open", action="store_true", help="Open generated HTML (or index.html) in default browser")
    ap.add_argument("--no-index", action="store_true", help="Skip rebuilding index.html")
    ap.add_argument("--rebuild-index", action="store_true", help="Only rebuild index.html from existing lessons")
    args = ap.parse_args(argv)

    if args.rebuild_index:
        root = html_root()
        idx_path, count = rebuild_index(root)
        opened, reason = open_in_browser(idx_path) if args.open else (False, None)
        res = {"ok": True, "index": str(idx_path), "lessons": count, "opened": opened}
        if reason:
            res["open_reason"] = reason
        print(json.dumps(res, ensure_ascii=False))
        return

    if not args.src or not args.dst:
        ap.print_help()
        sys.exit(4)

    src_path, dst_path = Path(args.src), Path(args.dst)
    build_lesson(src_path, dst_path)

    result: dict = {"ok": True, "html": str(dst_path)}
    if not args.no_index:
        root = html_root(dst_path.parent.parent)
        idx_path, count = rebuild_index(root)
        result["index"] = str(idx_path)
        result["lessons"] = count
    if args.open:
        opened, reason = open_in_browser(dst_path)
        result["opened"] = opened
        if reason:
            result["open_reason"] = reason

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
