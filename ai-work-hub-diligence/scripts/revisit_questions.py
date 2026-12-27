#!/usr/bin/env python3
"""Find earlier questions and relevant project passages without inferring any answers."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
import math
from pathlib import Path
import re
import unicodedata

TEXT = {".md", ".txt"}
ORIGINAL = re.compile(r"原始文字|逐字|访谈原文|原始记录|文字记录|文字转写|原始转录|transcript", re.I)
EXCLUDE = {"工作区", "历史版本", "备份", "旧版", "backup", "credentials", "运行记录"}
URL = re.compile(r"(?:https?|file)://\S+", re.I)
SENSITIVE = re.compile(r"(?i)密码|凭据|口令|password|private key|secret|(?:access|refresh)[_-]token|api[_-]key")
LINK = re.compile(r"\[([^\]]*)\]\((?:<[^>]+>|[^)]+)\)")
GENERIC = set("我们 你们 如何 为什么 什么 哪些 到底 想问 谁来 公司 当前 有没有 可以 这个 一个 哪个 需要 "
              "他们 上次 当时 以后 之前 如果 现在 怎么 情况 多少 的是 了吗 后续 这次 能否 还是 是否 "
              "团队 第一 一步 一起 一家 自己 具体 有时 已经 没有 当时 这个 这样 做的 这件 起来 "
              "事情 我想 看到 知道 真正 发生 判断 问题 上一 还有 这一 哪一 哪个 可以 能力 "
              "how why when the they will what could and who did that you this from with for".split())


def clean(line: str) -> str:
    stripped = URL.sub("", LINK.sub(r"\1", line))
    return " ".join(stripped.replace("*", "").strip(" -|").split())


def tokens(text: str) -> set[str]:
    terms = set()
    for word in re.findall(r"[a-z][a-z0-9_.-]*|\d+(?:\.\d+)?|[\u3400-\u9fff]+",
                           unicodedata.normalize("NFKC", text).casefold()):
        if re.match(r"[\u3400-\u9fff]", word):
            terms.update(word[n:n + 2] for n in range(len(word) - 1))
        elif len(word) >= 2:
            terms.add(word)
    return {w for w in terms - GENERIC if not (len(w) == 2 and set(w) & set("的吗了着和要是去你们有我也就"))}


def stamp(path: Path) -> str:
    for part in reversed(path.parts):
        if match := re.search(r"(?<!\d)(20\d{2})[-_]?(\d\d)[-_]?(\d\d)(?!\d)", part):
            try:
                return date(*map(int, match.groups())).isoformat()
            except ValueError:
                continue
    return ""


def safe(root: Path, path: Path) -> bool:
    try:
        return (path.is_relative_to(root) and path.resolve() == path and path.is_file()
                and path.suffix.casefold() in TEXT and not SENSITIVE.search(path.name)
                and not any(p.startswith((".", "~")) or p in EXCLUDE for p in path.relative_to(root).parts))
    except (OSError, RuntimeError):
        return False


def documents(project: Path):
    for folder, kind in (("输出文档/01_问题清单", "guide"), ("输出文档/02_交流纪要", "minutes"),
                         ("原始资料", "transcript"), ("解析文本", "transcript")):
        base = project / folder
        if base.is_symlink() or base.resolve() != base:
            continue
        for path in sorted(base.rglob("*")):
            if not safe(project, path):
                continue
            if kind == "transcript" and (not ORIGINAL.search(path.stem) or "智能纪要" in path.stem):
                continue
            yield path, kind
    for path in (project / "输出文档").glob("*_项目判断与todo.md"):
        if safe(project, path):
            yield path, "judgment"


def visible(path: Path):
    fence = ""
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for number, raw in enumerate(stream, 1):
            line = raw.strip()
            marker = re.match(r"^(\x60{3,}|~{3,})", line)
            if marker:
                if not fence:
                    fence = marker[1]
                elif marker[1].startswith(fence):
                    fence = ""
                continue
            if not line or fence or line.startswith(("<!--", ">")) or SENSITIVE.search(line):
                continue
            if body := clean(line):
                yield number, body


def check(project: Path, guide: Path | None = None, focus=(), limit: int = 2) -> dict:
    supplied = project.absolute()
    project = project.resolve(strict=True)
    if not (project / "输出文档").is_dir():
        raise ValueError("expected a project directory with 输出文档")
    inputs = [(None, q) for q in focus if q.strip() and not SENSITIVE.search(q)]
    if guide is not None:
        guide = guide.absolute()
        if guide.is_relative_to(supplied):
            guide = project / guide.relative_to(supplied)
        if not safe(project, guide) or not guide.is_relative_to(project / "输出文档/01_问题清单"):
            raise ValueError("expected Markdown or text under the project question folder")
        inputs += [(n, text) for n, text in visible(guide) if "?" in text or "？" in text]
    if not inputs:
        raise ValueError("supply a nonempty focus or a guide containing questions")
    interests = [tokens(q) for _, q in inputs]
    vocabulary = set().union(*interests)
    prior = []
    counts = Counter()
    skipped = []
    for path, kind in documents(project):
        if path == guide:
            continue
        rel = path.relative_to(project)
        try:
            rows = list(visible(path))
        except OSError:
            skipped.append(rel.as_posix())
            continue
        for i, (line, body) in enumerate(rows):
            words = tokens(body) & vocabulary
            if not words:
                continue
            row = {"kind": kind, "path": rel.as_posix(), "line": line,
                   "date": stamp(rel), "excerpt": body[:320]}
            if kind in {"minutes", "transcript"} and re.search("[?？]", body) and i + 1 < len(rows):
                after, context = rows[i + 1]
                if after <= line + 3 and not context.startswith("#"):
                    row["following"] = {"line": after, "excerpt": context[:320]}
            counts.update(words)
            prior.append((words, row))
    weights = {w: 1 + math.log((1 + len(prior)) / (1 + c)) for w, c in counts.items()}
    checks = []
    for (number, query), wanted in zip(inputs, interests):
        matched = []
        for words, row in prior:
            shared = wanted & words
            if not shared or (len(wanted) > 2 and len(shared) == 1 and max(map(len, shared)) < 5):
                continue
            if all(w.isdecimal() for w in shared):
                continue
            if len(wanted) > 8 and len(shared) < 3 and not any(len(w) >= 5 for w in shared):
                continue
            value = sum(weights[w] for w in sorted(shared))
            matched.append((value, row["date"], dict(row, overlap=sorted(shared))))
        groups = {"guide": [], "minutes": [], "transcript": [], "judgment": []}
        for _, _, item in sorted(matched, key=lambda x: x[:2], reverse=True):
            group = groups[item["kind"]]
            if len(group) < limit and all(p["excerpt"] != item["excerpt"] for p in group):
                group.append(item)
        checks.append({"line": number, "focus": query[:240], "candidates": groups})
    return {"checks": checks, "unreadable": skipped, "scope": "passage candidates only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", required=True, type=Path)
    parser.add_argument("--guide", type=Path)
    parser.add_argument("--focus", action="append", default=[])
    parser.add_argument("--limit", type=int, choices=range(1, 11), default=2)
    args = parser.parse_args()
    try:
        result = check(args.project_dir, args.guide, args.focus, args.limit)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
