"""search_code: read-only search of SPADE's own source (Luciano, 2026-12-07: the assistant must know where to look).

For questions about how SPADE is implemented and for code-change requests, the model gets file:line, the definition
line and the first docstring lines, and cites them. Only src/, configs/ and scripts/ of this repository are read;
nothing outside them, nothing is executed or written."""

from __future__ import annotations

import ast
import re
from functools import lru_cache
from pathlib import Path

from driveflow.assistant.catalog import GENERIC_WORDS, _norm
from driveflow.assistant.core.loop import Tool, ToolFailure
from driveflow.assistant.core.policy import SessionState

REPO = Path(__file__).resolve().parents[3]
ROOTS = ("src/driveflow", "configs", "scripts")
SUFFIXES = (".py", ".yaml", ".yml")
MAX_HITS = 6
DOC_LINES = 4
#: identifiers worth looking up as definitions: snake_case, CamelCase, dotted names
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+|\b[A-Za-z]*_[A-Za-z0-9_]+\b|\b[a-z]+[A-Z][A-Za-z0-9]*\b|\b[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*\b"
                   r"|\b[A-Z]{3,}[A-Z0-9]*\b")


@lru_cache(maxsize=1)
def _index() -> list:
    """(path, line, kind, name, signature, doc) for every def/class/assignment at module or class level, and every YAML top-level key."""
    out = []
    for root in ROOTS:
        base = REPO / root
        if not base.exists():
            continue
        for f in sorted(base.rglob("*")):
            if f.suffix not in SUFFIXES or "__pycache__" in f.parts:
                continue
            rel = str(f.relative_to(REPO))
            text = f.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            if f.suffix == ".py":
                try:
                    tree = ast.parse(text)
                except SyntaxError:
                    continue
                mod_doc = (ast.get_docstring(tree) or "").strip()
                out.append((rel, 1, "module", Path(rel).stem, rel, "\n".join(mod_doc.splitlines()[:DOC_LINES])))
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        doc = (ast.get_docstring(node) or "").strip()
                        out.append((rel, node.lineno, "class" if isinstance(node, ast.ClassDef) else "def", node.name,
                                    lines[node.lineno - 1].strip()[:200], "\n".join(doc.splitlines()[:DOC_LINES])))
                    elif isinstance(node, ast.Assign) and node.col_offset == 0:
                        for t in node.targets:
                            if isinstance(t, ast.Name):
                                out.append((rel, node.lineno, "assign", t.id, lines[node.lineno - 1].strip()[:200], ""))
            else:
                for i, ln in enumerate(lines, 1):
                    m = re.match(r"^([A-Za-z_][\w-]*):", ln)
                    if m:
                        out.append((rel, i, "key", m.group(1), ln.strip()[:200], ""))
    return out


def _hit(e) -> dict:
    rel, line, kind, name, sig, doc = e
    return {"file": rel, "line": line, "kind": kind, "name": name, "definition": sig, "doc": doc, "cite": f"{rel}:{line}"}


def search_code(state: SessionState, query: str) -> dict:
    q = query or ""
    idents = []
    for t in IDENT.findall(q):
        for part in [t] + t.split("."):
            if part and part not in idents:
                idents.append(part)
    words = [w for w in _norm(q).split() if len(w) > 2 and w not in GENERIC_WORDS]
    if not idents and not words:
        raise ToolFailure("give a function, class, file or two specific words to look for")
    idx = _index()
    exact = [e for e in idx if e[3] in idents or any(e[0].endswith(i.replace(".", "/") + ".py") for i in idents if "." in i)]
    exact.sort(key=lambda e: ({"class": 0, "def": 1, "module": 2, "assign": 3, "key": 4}[e[2]], e[0], e[1]))
    scored = []
    if words:
        for e in idx:
            if e in exact:
                continue
            hay = _norm(" ".join([e[0], e[3].replace("_", " "), e[5]]))
            n = sum(1 for w in words if re.search(rf"\b{re.escape(w)}", hay))
            if n >= max(1, min(2, len(words))):
                scored.append((n, e))
        scored.sort(key=lambda x: (-x[0], x[1][0], x[1][1]))
    hits = [_hit(e) for e in exact[:MAX_HITS]] + [_hit(e) for _n, e in scored[: max(0, MAX_HITS - len(exact))]]
    return {"query": q, "hits": hits[:MAX_HITS], "searched": list(ROOTS),
            "note": "cite file:line from these hits; describe only what they show. For a change request, propose files, functions, "
                    "the change and a test from these hits, and say it is a proposal that was not applied."
            if hits else "nothing found in src/, configs/ or scripts/ for this query: try other words, or say SPADE's code does not show it"}


def _schema(props: dict, required: list) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


CODE_TOOLS = [
    Tool("search_code", "Search SPADE's own source code (src/, configs/, scripts/) for a function, class, file or behaviour; returns "
         "file:line, the definition and its docstring. Use it for questions on how SPADE is implemented and for code-change requests.",
         _schema({"query": {"type": "string", "description": "e.g. 'update_draft', 'gui_confirm ticket', 'sidebar queue summary'"}}, ["query"]), search_code),
]
