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
NOTE = re.compile(r"导读|逐页(?:中文|英文|双语|中英)?(?:解读|翻译|对照)|"
                  r"(?<![a-z])(?:reading[ _-]notes?|page[ _-]commentary)(?![a-z])", re.I)
QUESTIONS = re.compile(r"提纲|问题清单|访谈问题|(?<![a-z])(?:interview[ _-]guide|questions?)(?![a-z])", re.I)
MENTION = re.compile(r"<mention-user\b[^<>]{0,500}/\s*>", re.I)
USER_ID = re.compile(r"""(<cite\b[^<>]{0,512}?)\s+user-id=["'][^"'<>]*["']""", re.I)
GRAY = re.compile(r"""<text\s+color=["']gray["']\s*>[^<>]{0,96}</text>""", re.I)
CLOCK = re.compile(r"""<text\s+color=["']gray["']\s*>\d{1,3}:[0-5]\d:[0-5]\d</text>$""", re.I)
GENERIC = set("我们 你们 如何 为什么 什么 哪些 到底 想问 谁来 公司 当前 有没有 可以 这个 一个 哪个 需要 "
              "他们 上次 当时 以后 之前 如果 现在 怎么 情况 多少 的是 了吗 后续 这次 能否 还是 是否 "
              "团队 第一 一步 一起 一家 自己 具体 有时 已经 没有 当时 这个 这样 做的 这件 起来 "
              "事情 我想 看到 知道 真正 发生 判断 问题 上一 还有 这一 哪一 哪个 可以 能力 "
              "how why when the they will what could and who did that you this from with for".split())


def clean(line: str) -> str:
    line = USER_ID.sub(r"\1", MENTION.sub("〔未具名〕", line))
    stripped = URL.sub("", LINK.sub(r"\1", line))
    return " ".join(stripped.replace("*", "").strip(" -|").split())


DISCOURSE = re.compile(
    r"上次|刚开始|一开始|有可能|可能|如果|这种|这样|那个|这个|哪些|哪个|怎么|什么|后来|有时|时候|"
    r"最后|下一步|接下来|先说|提到|对方|具体|团队|能否|开始|完成|发现|之前|以后|现在|问题|"
    r"愿意|留下来|第一次|时间点|反而|实际情况|例子|自己|最近一次|一段|一组|同样|不同|一起|一个|"
    r"我想|给到|一块|觉得|方便|透露|地方|在哪|大概|比较|明白|然后|后面|前面|其实|一次|之后|"
    r"事情|东西|应该|只能|比如|特别|回到|一点|理解|下个|这笔|刚才|经常|以前|主要|出现|回来"
)
FILLER = set("would will when your what which where their then with from this before please".split())
BROAD = set("客户 数据 时间 阶段 第一 系统 结果 需求 方案 工作 模型 环境 平台 个人 年份 一周 明年 今年 "
            "处理 直接 讨论 比较 第二 真正 第三 事情 领域 内容 公司 想法 实际 目前 里面 其他 一样 解决 它还 之前 bp fa "
            "customer data time system work result model platform year".split())
# Equivalent single-digit spoken / written amounts. Never convert currencies or approximate a number.
AMOUNT = re.compile(r"(?<![0-9.,零一二两三四五六七八九十百千万亿])"
                    r"([一二两三四五六七八九]|[0-9]+(?:\.[0-9]+)?)\s*个?\s*(亿|万)(?![亿万])")
DIGIT = str.maketrans("一二两三四五六七八九", "1223456789")


def tokens(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<!\d)(?:\d{1,2}:)?\d{1,2}:\d{2}(?!\d)", " ", text)
    terms = {"@" + n.translate(DIGIT) + unit for n, unit in AMOUNT.findall(text)}
    text = DISCOURSE.sub(" ", text)
    for word in re.findall(r"[a-z][a-z0-9_.-]*|\d+(?:\.\d+)?|[\u3400-\u9fff]+", text):
        if re.match(r"[\u3400-\u9fff]", word):
            terms.update(word[n:n + 2] for n in range(len(word) - 1))
        elif len(word) >= 2:
            terms.add(word.rstrip(".-"))
    return {w for w in terms - GENERIC - FILLER if len(w) > 1
            and not (len(w) == 2 and set(w) & set("的吗了着和要是去你们有我也就"))}


def windows(body: str):
    """Keep all matching evidence in the returned excerpt, including the end of long turns."""
    for start in range(0, len(body), 180):
        # Avoid inventing a new amount token by cutting a number at the window edge.
        end = start + 300
        numbers = "0123456789.,零一二两三四五六七八九十百千万亿"
        if start and body[start - 1] in numbers:
            while start < end and start < len(body) and body[start] in numbers:
                start += 1
        if end < len(body) and body[end] in "万亿":
            while end > start and body[end - 1] in "万亿":
                end -= 1
        yield start, body[start:end]
        if end >= len(body):
            break


def score(wanted: set[str], shared: set[str], weights: dict, support: Counter):
    if not shared or all(w.isdecimal() for w in shared):
        return 0
    distinct = shared - BROAD
    anchors = {w for w in distinct if not w.isdecimal()}
    if len(wanted) > 1 and not anchors:
        return 0
    if len(wanted) > 2 and (len(shared) == 1 or (len(wanted) > 8 and len(anchors) == 1)):
        if not any(w.startswith("@") or len(w) >= 4 or support[w] >= 2 for w in anchors):
            return 0
    return sum(weights[w] * (3 if w.startswith("@") else 0.2 if w in BROAD else 1)
               * (1 + 0.35 * support[w]) for w in sorted(shared))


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
            # Keep reading notes separate even when they contain rhetorical questions.
            if kind == "guide" and NOTE.search(path.stem) and not QUESTIONS.search(path.stem):
                continue
            yield path, kind
    for path in (project / "输出文档").glob("*_项目判断与todo.md"):
        if safe(project, path):
            yield path, "judgment"


def turn_header(line: str) -> bool:
    """Recognize standalone marked-up speaker and time rows. Keep quoted prose intact."""
    if len(line) > 700 or not line.startswith("<"):
        return False
    end = CLOCK.search(line)
    if not end or re.search(r"[?？。！!]", line):
        return False
    tags = line[:end.start()].strip()
    return bool(tags) and not GRAY.sub("", MENTION.sub("", tags)).strip()


def passages(path: Path):
    """Report whether a visible passage is contiguous with the previous one."""
    fence = ""
    last = None
    header = False
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for number, raw in enumerate(stream, 1):
            line = raw.strip()
            marker = re.match(r"^(\x60{3,}|~{3,})", line)
            if marker:
                if not fence:
                    fence = marker[1]
                elif marker[1].startswith(fence):
                    fence = ""
                last = None
                continue
            if not line:
                continue
            if fence or line.startswith(("<!--", ">")) or SENSITIVE.search(line):
                last = None
                continue
            if turn_header(line):
                if header:
                    last = None
                header = True
                continue
            body = clean(line)
            if body:
                adjacent = last is not None and number - last <= (4 if header else 3)
                yield number, body, adjacent
            last = number if body else None
            header = False


def visible(path: Path):
    for number, body, _ in passages(path):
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
    evidence = {}
    skipped = []
    guide_date = stamp(guide.relative_to(project)) if guide else ""
    for path, kind in documents(project):
        if path == guide:
            continue
        rel = path.relative_to(project)
        dated = stamp(rel)
        try:
            rows = list(passages(path))
        except OSError:
            skipped.append(rel.as_posix())
            continue
        for i, (line, body, _) in enumerate(rows):
            seen = set()
            for offset, fragment in windows(body):
                words = tokens(fragment) & vocabulary
                if not words:
                    continue
                row = {"kind": kind, "path": rel.as_posix(), "line": line,
                       "date": dated, "excerpt": fragment}
                if offset:
                    row["offset"] = offset
                if dated and guide_date:
                    row["timing"] = ("later" if dated > guide_date else
                                     "earlier" if dated < guide_date else "same_day")
                if kind in {"minutes", "transcript"} and re.search("[?？]", fragment) and i + 1 < len(rows):
                    after, context, adjacent = rows[i + 1]
                    if adjacent and not context.startswith("#") and offset + len(fragment) == len(body):
                        row["following"] = {"line": after, "excerpt": context[:320]}
                seen.update(words)
                prior.append((words, row))
            counts.update(seen)
            if kind in {"minutes", "transcript"}:
                for w in seen:
                    evidence.setdefault(w, set()).add(kind)
    weights = {w: 1 + math.log((1 + len(prior)) / (1 + c)) for w, c in counts.items()}
    support = Counter({w: len(kinds) for w, kinds in evidence.items()})
    checks = []
    for (number, query), wanted in zip(inputs, interests):
        matched = []
        for words, row in prior:
            shared = wanted & words
            if value := score(wanted, shared, weights, support):
                matched.append((value, row["date"], dict(row, overlap=sorted(shared))))
        groups = {"guide": [], "minutes": [], "transcript": [], "judgment": []}
        for _, _, item in sorted(matched, key=lambda x: x[:2], reverse=True):
            group = groups[item["kind"]]
            if len(group) < limit and all(p["excerpt"] != item["excerpt"] and
                                          (p["path"], p["line"]) != (item["path"], item["line"])
                                          for p in group):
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
