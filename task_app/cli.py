from __future__ import annotations

import argparse
import datetime as _dt
import textwrap
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from task_app.models import Plan, Task, TaskStatus
from task_app.storage import load_plan, save_plan


def _plan_from_dict(d: Dict[str, Any]) -> Plan:
    tasks: List[Task] = []
    for t in d.get("tasks", []) or []:
        tasks.append(
            Task(
                id=str(t.get("id", "")),
                title=str(t.get("title", "")),
                status=t.get("status", "pending"),
                details_md=str(t.get("details_md", "")),
                depends_on=list(t.get("depends_on", []) or []),
                tags=list(t.get("tags", []) or []),
            )
        )
    return Plan(
        meta=dict(d.get("meta", {}) or {}),
        context_md=str(d.get("context_md", "")),
        opportunity_output_schema_md=str(d.get("opportunity_output_schema_md", "")),
        option_chain_schema_md=str(d.get("option_chain_schema_md", "")),
        overview_schema_md=str(d.get("overview_schema_md", "")),
        strategy_types=list(d.get("strategy_types", []) or []),
        tasks=tasks,
    )


def _ensure_initialized(path: Optional[str] = None) -> Path:
    d = load_plan(path)
    if d:
        return Path(path) if path else (Path(__file__).resolve().parent / "data" / "plan.json")

    # Create a starter plan (we populate it in-repo).
    now = _dt.datetime.now().isoformat(timespec="seconds")
    plan = Plan(
        meta={
            "created_at": now,
            "version": "1",
            "note": "Repo-local planning store for option strategy work (Tehran market).",
        }
    )
    return save_plan(plan, path)


def cmd_list(args: argparse.Namespace) -> int:
    _ensure_initialized(args.path)
    plan = _plan_from_dict(load_plan(args.path))

    tasks = plan.tasks
    if args.status:
        tasks = [t for t in tasks if t.status == args.status]

    if not tasks:
        print("(no tasks)")
        return 0

    for t in tasks:
        print(f"{t.id}\t[{t.status}]\t{t.title}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    _ensure_initialized(args.path)
    plan = _plan_from_dict(load_plan(args.path))
    t = plan.get_task(args.id)
    if not t:
        print(f"Task not found: {args.id}")
        return 2

    print(f"{t.id} [{t.status}]")
    print(t.title)
    if t.depends_on:
        print("\nDepends on:", ", ".join(t.depends_on))
    if t.tags:
        print("Tags:", ", ".join(t.tags))
    if t.details_md.strip():
        print("\n" + t.details_md.rstrip())
    return 0


def cmd_set_status(args: argparse.Namespace) -> int:
    _ensure_initialized(args.path)
    raw = load_plan(args.path)
    plan = _plan_from_dict(raw)
    t = plan.get_task(args.id)
    if not t:
        print(f"Task not found: {args.id}")
        return 2

    t.status = args.status
    save_plan(plan, args.path)
    print(f"Updated {t.id} -> {t.status}")
    return 0


def _export_md(plan: Plan) -> str:
    lines: List[str] = []
    lines.append("# Option Strategy Planning\n")
    if plan.meta:
        lines.append("## Meta\n")
        for k, v in plan.meta.items():
            lines.append(f"- **{k}**: {v}")
        lines.append("")

    if plan.context_md.strip():
        lines.append("## Context\n")
        lines.append(plan.context_md.rstrip())
        lines.append("")

    if plan.option_chain_schema_md.strip():
        lines.append("## Option Chain Schema\n")
        lines.append(plan.option_chain_schema_md.rstrip())
        lines.append("")

    if plan.overview_schema_md.strip():
        lines.append("## Overview Schema\n")
        lines.append(plan.overview_schema_md.rstrip())
        lines.append("")

    if plan.opportunity_output_schema_md.strip():
        lines.append("## Opportunity Output Schema (Target)\n")
        lines.append(plan.opportunity_output_schema_md.rstrip())
        lines.append("")

    if plan.strategy_types:
        lines.append("## Strategy Types\n")
        for s in plan.strategy_types:
            lines.append(f"- `{s}`")
        lines.append("")

    lines.append("## Tasks\n")
    if not plan.tasks:
        lines.append("(no tasks)")
        return "\n".join(lines).rstrip() + "\n"

    for t in plan.tasks:
        lines.append(f"### {t.id} — {t.title}")
        lines.append(f"- **status**: `{t.status}`")
        if t.depends_on:
            lines.append(f"- **depends_on**: {', '.join(f'`{x}`' for x in t.depends_on)}")
        if t.tags:
            lines.append(f"- **tags**: {', '.join(f'`{x}`' for x in t.tags)}")
        if t.details_md.strip():
            lines.append("")
            lines.append(t.details_md.rstrip())
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def cmd_export_md(args: argparse.Namespace) -> int:
    _ensure_initialized(args.path)
    plan = _plan_from_dict(load_plan(args.path))
    out_md = _export_md(plan)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(out_md, encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="task_app", description="Repo-local task app (planning store).")
    p.add_argument("--path", default=None, help="Optional path to plan.json (defaults to task_app/data/plan.json).")

    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("list", help="List tasks.")
    sp.add_argument("--status", default=None, choices=["pending", "in_progress", "completed", "cancelled"])
    sp.set_defaults(fn=cmd_list)

    sp = sub.add_parser("show", help="Show a task by id.")
    sp.add_argument("id")
    sp.set_defaults(fn=cmd_show)

    sp = sub.add_parser("set-status", help="Update a task status.")
    sp.add_argument("id")
    sp.add_argument("status", choices=["pending", "in_progress", "completed", "cancelled"])
    sp.set_defaults(fn=cmd_set_status)

    sp = sub.add_parser("export-md", help="Export plan as markdown.")
    sp.add_argument("--out", required=True, help="Output markdown path (e.g. planning/PLAN.md).")
    sp.set_defaults(fn=cmd_export_md)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.fn(args))


