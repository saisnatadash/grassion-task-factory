"""Writes report.json and a readable report.md / report.html."""
from __future__ import annotations

import html
from pathlib import Path

from .util import write_json


def _fmt(v):
    return "n/a" if v is None else v


def write(out: Path, meta: dict, tasks: list[dict], rejected: list[dict]) -> None:
    write_json(out / "report.json", {"meta": meta, "tasks": tasks, "rejected": rejected})
    rows = []
    for t in tasks:
        h = t.get("harbor", {})
        m = t.get("mutation", {})
        rows.append([t["task_id"], t["title"], t["module"], str(t["counts"]["feature_tests"]),
                     str(_fmt(h.get("nop", {}).get("reward"))), str(_fmt(h.get("oracle", {}).get("reward"))),
                     f"{m.get('killed', 0)}/{m.get('total', 0)}", str(t["attempts"]), "kept"])
    md = [f"# Task factory report", "", f"Repository: {meta['repo']} @ `{meta['commit']}`", f"Model: {meta['model']}", "",
          "| Task | Title | Module | Feature tests | nop | oracle | Mutants caught | Attempts | Status |",
          "|---|---|---|---|---|---|---|---|---|"]
    md += ["| " + " | ".join(r) + " |" for r in rows]
    md += ["", "## Rejected candidates", ""]
    md += [f"- {r.get('id')}: {r.get('reason')}" for r in rejected] or ["- none"]
    (out / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    head = "".join(f"<th>{h}</th>" for h in ["Task", "Title", "Module", "Feature tests", "nop", "oracle", "Mutants caught", "Attempts", "Status"])
    body = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows)
    rej = "".join(f"<li>{html.escape(str(r.get('id')))}: {html.escape(str(r.get('reason')))}</li>" for r in rejected) or "<li>none</li>"
    (out / "report.html").write_text(f"""<!doctype html><meta charset=utf-8><title>Task factory report</title>
<style>body{{font-family:system-ui;margin:40px;color:#111}}table{{border-collapse:collapse}}td,th{{border:1px solid #ddd;padding:6px 10px;text-align:left}}th{{background:#f3f4f6}}</style>
<h1>Grassion task factory report</h1><p>Repository: {html.escape(meta['repo'])} @ <code>{meta['commit']}</code><br>Model: {html.escape(meta['model'])}</p>
<table><tr>{head}</tr>{body}</table><h2>Rejected candidates</h2><ul>{rej}</ul>""", encoding="utf-8")
