#!/usr/bin/env python3
"""Validate the portable research-notebook package and its example render."""
from __future__ import annotations

import json
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "SKILL.md", "skill.json", "agents/openai.yaml", "LICENSE",
    "references/notebook-contract.md", "templates/notebook.example.json",
    "templates/style.css", "scripts/build_notebook.py", "tests/test_structure.py",
    "tests/fixtures/reconciled-count-fixture.json",
)


def fail(message: str) -> None:
    raise AssertionError(message)


def load_builder():
    path = ROOT / "scripts" / "build_notebook.py"
    namespace = {"__name__": "build_notebook", "__file__": str(path)}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
    module = types.ModuleType("build_notebook")
    module.__dict__.update(namespace)
    return module


def check_files() -> None:
    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            fail(f"missing required file: {rel}")


def check_metadata() -> None:
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    for text in ("name: research-notebook", "## Inputs and outputs", "literature-evidence-synthesis", "Laya", "link` block", "structured reconciled count model"):
        if text not in skill:
            fail(f"SKILL.md missing boundary or documentation text: {text!r}")
    manifest = json.loads((ROOT / "skill.json").read_text(encoding="utf-8"))
    if manifest.get("name") != ROOT.name:
        fail("skill.json name does not match directory")
    if manifest.get("boundaries", [None])[0] != "does not retrieve literature or make inclusion decisions":
        fail("manifest must preserve the literature-workflow boundary")
    agent = (ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
    if "allow_implicit_invocation: true" not in agent:
        fail("agents/openai.yaml must allow normal discovery")


def check_style() -> None:
    css = (ROOT / "templates" / "style.css").read_text(encoding="utf-8")
    for marker in ("--paper: #f5f8fa", "--accent: #0f766e", "--navy: #10233f", ".site-bar", ".bookmarks", ".table-wrap", "@media print"):
        if marker not in css:
            fail(f"stylesheet missing required BIL visual or print contract: {marker}")


def check_example() -> str:
    builder = load_builder()
    data = json.loads((ROOT / "templates" / "notebook.example.json").read_text(encoding="utf-8"))
    document = builder.build(data)
    if builder.check_offline(document):
        fail(f"example violates offline contract: {builder.check_offline(document)}")
    for marker in ("Research Notebook", 'role="tablist"', 'role="tabpanel"', "Search strategy", "Screening audit", "Results"):
        if marker not in document:
            fail(f"example render missing {marker!r}")
    if "Reconciled real-run flow" in document:
        fail("example must not fabricate a PRISMA-like flow")
    if "A 20-record QC sample cannot establish a false-negative rate" not in document:
        fail("render must state the QC sample limitation")
    return document


def check_cli() -> None:
    builder = load_builder()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "notebook.html"
        code = builder.main(["--data", str(ROOT / "templates" / "notebook.example.json"), "--out", str(out)])
        if code != 0 or not out.exists() or out.stat().st_size < 5000:
            fail("builder CLI did not write a substantial notebook")


def main() -> int:
    try:
        check_files(); check_metadata(); check_style(); check_example(); check_cli()
    except AssertionError as exc:
        print(f"FAIL {ROOT.name}: {exc}")
        return 1
    print(f"OK   {ROOT.name}: package, BIL style, offline example, source-link, tab, and literature safeguards")
    return 0


if __name__ == "__main__":
    sys.exit(main())
