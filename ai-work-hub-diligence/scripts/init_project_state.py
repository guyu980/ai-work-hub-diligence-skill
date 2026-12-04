#!/usr/bin/env python3
"""Initialize a diligence project with one stable judgment and state file."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from validate_project import ENUMS


JUDGMENT_LABELS = {
    "invest": "建议投资",
    "continue": "继续推进",
    "pause": "暂缓",
    "pass": "不投",
    "invested": "已投",
}


JUDGMENT_TEMPLATE = """# {name} 项目判断与 todo

最近更新：{today}

## 当前一句话判断

待阅读首批材料后填写。

## 项目核心逻辑

## 关键事实与经营情况

<!-- 重要指标就地标明期间、单位、实际/预测和来源，不按来源层级重复叙述。 -->

## 团队技术背景与可信度

## 估值与融资

## 主要风险与待核验

## Memory Graph 联想

## 当前核心 todo

## 判断变化记录
"""


def relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None, judgment_text: str | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace-root", required=True)
    parser.add_argument("--project-name", required=True)
    parser.add_argument("--project-dir")
    parser.add_argument("--sector", default="")
    parser.add_argument("--intake-mode", default="live")
    parser.add_argument("--historical-outcome", default="not_applicable")
    parser.add_argument("--review-status", default="not_applicable")
    parser.add_argument("--historical-decision-date", default="")
    parser.add_argument("--review-as-of", default="")
    parser.add_argument("--decision", choices=[*JUDGMENT_LABELS, "observe"])
    parser.add_argument("--play", default="tbd")
    parser.add_argument("--position-size", default="tbd")
    parser.add_argument("--price-view", default="unknown")
    parser.add_argument("--process-stage")
    parser.add_argument("--confidence", default="medium")
    parser.add_argument("--judgment-display")
    parser.add_argument(
        "--project-status",
        choices=["reviewing", "portfolio", "archived", "active"],
        help="New projects default to reviewing. Use portfolio for a current holding.",
    )
    args = parser.parse_args(argv)
    if "/" in args.project_name or "\\" in args.project_name:
        parser.error("project-name cannot contain path separators; use aliases")
    portfolio = args.project_status == "portfolio"
    decision = args.decision or ("invested" if portfolio else "continue")
    if decision == "observe":
        decision = "pause"
    judgment = JUDGMENT_LABELS[decision] if args.decision or portfolio else "待初筛"
    values = {
        "intake_mode": args.intake_mode,
        "historical_outcome": args.historical_outcome,
        "review_status": args.review_status,
        "process_stage": args.process_stage or ("monitoring" if portfolio else "screening"),
        "investment_decision": decision,
        "recommended_play": args.play,
        "position_size": args.position_size,
        "price_view": args.price_view,
        "confidence": args.confidence,
    }
    for key, value in values.items():
        if value not in ENUMS[key]:
            parser.error(f"invalid {key}: {value}")

    workspace_root = Path(args.workspace_root).expanduser().resolve()
    projects_root = workspace_root / "项目"
    archive_root = projects_root / "归档"
    parent = archive_root if args.project_status == "archived" else projects_root
    project_dir = Path(args.project_dir).expanduser().resolve() if args.project_dir else parent / args.project_name
    in_archive = project_dir.parent == archive_root
    values["project_status"] = args.project_status or ("archived" if in_archive else "reviewing")
    if in_archive != (values["project_status"] == "archived"):
        parser.error("archived status and the project location under 项目/归档 must agree")
    if values["project_status"] == "archived":
        values["process_stage"] = "archived"
        if not args.decision:
            values["investment_decision"] = "pause"
            judgment = "已归档"
    elif values["process_stage"] == "archived":
        parser.error("open project cannot use process_stage=archived")
    for location in (projects_root / args.project_name, projects_root / "归档" / args.project_name):
        if location.resolve() != project_dir.resolve() and location.is_dir():
            parser.error(f"existing project directory at {location}; reuse its judgment and state")
    for name in ("原始资料", "解析文本", "输出文档"):
        (project_dir / name).mkdir(parents=True, exist_ok=True)
    state_path = project_dir / "输出文档" / f"{args.project_name}_项目状态.json"
    if state_path.exists():
        raise SystemExit(f"Refusing to overwrite existing state: {state_path}")
    judgment_path = (
        project_dir / "输出文档" / f"{args.project_name}_项目判断与todo.md"
    )
    if not judgment_path.exists():
        legacy_candidates = sorted(
            (project_dir / "输出文档").glob("*项目判断*todo*.md")
        )
        if legacy_candidates:
            raise SystemExit(
                "A non-canonical running judgment already exists; rename it "
                f"to {judgment_path.name} before initialization: "
                f"{legacy_candidates[0]}"
            )
        if judgment_text is None:
            judgment_text = JUDGMENT_TEMPLATE.format(name=args.project_name, today=str(date.today()))
        try:
            with judgment_path.open("x", encoding="utf-8") as file:
                file.write(judgment_text)
        except FileExistsError:
            raise SystemExit(f"Judgment appeared during initialization; reopen the project: {judgment_path}")
    today = str(date.today())
    payload = {
        "schema_version": 2,
        "type": "project_state",
        "project_id": f"project:{args.project_name}",
        "name": args.project_name,
        "aliases": [],
        "primary_sector": args.sector,
        "tags": [],
        **values,
        "historical_decision_date": args.historical_decision_date,
        "review_as_of": args.review_as_of,
        "judgment_display": args.judgment_display or judgment,
        "stage": "",
        "valuation": "",
        "summary": "",
        "blocking_gates": [],
        "watch_signals": [],
        "related_projects": [],
        "counterexamples": [],
        "source_refs": [],
        "running_judgment_path": relative(judgment_path, workspace_root),
        "created_at": today,
        "updated_at": today,
    }
    try:
        with state_path.open("x", encoding="utf-8") as file:
            file.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    except FileExistsError:
        raise SystemExit(f"Refusing to overwrite existing state: {state_path}")
    print(f"Initialized project state: {state_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
