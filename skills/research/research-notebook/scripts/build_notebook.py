#!/usr/bin/env python3
"""Build a self-contained Research Notebook HTML file from local JSON input."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STYLESHEET = ROOT / "templates" / "style.css"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SENSITIVE_KEY = re.compile(r"(?:participant|patient|subject|account)(?:[_-]?(?:id|identifier|data))?$", re.I)
LITERATURE_ORDER = ("search strategy", "screening audit", "results")
STATUS_NAMES = {"current", "pending", "proposed", "unapproved", "invalidated", "historical"}
RESOURCE_ATTRIBUTES = {
    "link": ("href",), "script": ("src",), "img": ("src", "srcset"),
    "iframe": ("src",), "frame": ("src",), "embed": ("src",),
    "object": ("data",), "audio": ("src",), "video": ("src", "poster"),
    "source": ("src", "srcset"), "track": ("src",), "input": ("src",),
    "image": ("href", "xlink:href"), "body": ("background",),
}
CSS_RESOURCE = re.compile(r"@import\b|url\s*\(", re.I)


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def required(mapping: dict, key: str, kind: type, where: str) -> object:
    if key not in mapping:
        raise ValueError(f"{where}: missing {key!r}")
    value = mapping[key]
    if not isinstance(value, kind):
        raise ValueError(f"{where}: {key!r} must be {kind.__name__}")
    return value


def check_safe_input(value: object, path: str = "input") -> None:
    """Reject obvious row-level data keys before rendering escaped text."""
    if isinstance(value, dict):
        for key, item in value.items():
            if SENSITIVE_KEY.fullmatch(str(key)):
                raise ValueError(f"{path}: participant-level field {key!r} is not allowed")
            check_safe_input(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            check_safe_input(item, f"{path}[{index}]")


def slug(value: object, where: str) -> str:
    value = required({"value": value}, "value", str, where)
    if not SLUG.fullmatch(value):
        raise ValueError(f"{where}: id must be a lowercase hyphenated slug")
    return value


def status(value: object) -> tuple[str, str]:
    """Keep a project's status label while using a safe known visual state."""
    label = str(value or "pending").strip() or "pending"
    visual = label.lower()
    return label, visual if visual in STATUS_NAMES else "pending"


def status_badge(label: str, value: object) -> str:
    text, visual = status(value)
    return f'<span class="status {esc(visual)}">{esc(label)}: {esc(text)}</span>'


def safe_href(value: object, where: str) -> str:
    """Accept a user-clickable bibliographic locator, never an executable scheme."""
    href = required({"href": value}, "href", str, where).strip()
    parsed = urlsplit(href)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{where}: href must be an absolute http or https URL")
    return href


def render_table(block: dict) -> str:
    columns = required(block, "columns", list, "table block")
    rows = required(block, "rows", list, "table block")
    if not columns:
        raise ValueError("table block: columns must not be empty")
    caption = esc(block.get("caption", "Table"))
    head = "".join(f'<th scope="col">{esc(column)}</th>' for column in columns)
    body = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(columns):
            raise ValueError("table block: every row must match the number of columns")
        body.append("<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>")
    if not body:
        body.append(f'<tr><td colspan="{len(columns)}" class="small">No records.</td></tr>')
    return (f'<p class="table-scroll-hint" hidden>Scroll table horizontally →</p>'
            f'<div class="table-wrap" tabindex="0" role="region" aria-label="{caption} table">'
            f'<table><caption>{caption}</caption><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def render_list(items: object, ordered: bool = False) -> str:
    if not isinstance(items, list) or not items:
        return '<p class="small">None recorded.</p>'
    tag = "ol" if ordered else "ul"
    return f'<{tag} class="labeled-list">{"".join(f"<li>{esc(item)}</li>" for item in items)}</{tag}>'


def render_search_strategy(block: dict) -> str:
    instruction = str(required(block, "screening_instruction", str, "search strategy"))
    if not instruction.strip():
        raise ValueError("search strategy: screening_instruction must not be empty")
    # The one instruction string is displayed unchanged (apart from HTML escaping).
    # Never reconstruct a supposedly exact agent prompt from separate display prose.
    return (
        f'<h3>Sources and routes</h3>{render_list(block.get("sources", []))}'
        f'<h3>Exact search queries</h3>{render_list(block.get("queries", []))}'
        '<h3 class="screening-instruction-heading">Screening agent instruction</h3>'
        '<details class="screening-instruction"><summary>View exact prompt and gates</summary>'
        f'<pre>{esc(instruction)}</pre></details>'
    )


def render_screening_audit(block: dict) -> str:
    sample = required(block, "sample_definition", str, "screening audit")
    checkpoint = required(block, "checkpoint", str, "screening audit")
    result = required(block, "sample_result", str, "screening audit")
    if not str(result).strip():
        raise ValueError("screening audit: sample_result must record observations")
    return (
        '<div class="note">'
        f"<p>{esc(sample)}</p>"
        f"<p>{esc(checkpoint)}</p>"
        f"<p><strong>Sample result:</strong> {esc(result)}</p>"
        "<p><strong>Interpretation limit:</strong> A 20-record QC sample cannot establish a false-negative rate or guarantee that no eligible records were missed.</p>"
        "</div>"
    )


def count(value: object, where: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{where}: count must be a non-negative integer")
    return value


def count_group(block: dict, name: str, fields: tuple[str, ...]) -> dict[str, int]:
    group = required(block, name, dict, "PRISMA-like count model")
    return {field: count(group.get(field), f"PRISMA-like count model.{name}.{field}") for field in fields}


def render_prisma_flow(block: dict) -> str:
    if "stages" in block or "run_status" in block:
        raise ValueError("PRISMA-like flow uses counts and run_provenance; a stages array or run_status is insufficient")
    counts = required(block, "counts", dict, "PRISMA-like flow")
    identification = count_group(counts, "identification", ("total", "dedup", "duplicates"))
    screened = count_group(counts, "screened", ("total", "promoted", "uncertain", "excluded"))
    sought = count_group(counts, "sought", ("total", "assessed", "awaiting"))
    assessed = count_group(counts, "assessed", ("total", "included", "excluded"))
    invariants = (
        ("identification", identification["total"], identification["dedup"] + identification["duplicates"]),
        ("screened", screened["total"], screened["promoted"] + screened["uncertain"] + screened["excluded"]),
        ("sought", sought["total"], sought["assessed"] + sought["awaiting"]),
        ("assessed", assessed["total"], assessed["included"] + assessed["excluded"]),
    )
    for stage, total, components in invariants:
        if total != components:
            raise ValueError(f"PRISMA-like count model: {stage} total does not equal its component counts")
    provenance = required(block, "run_provenance", dict, "PRISMA-like flow")
    provenance_values = {}
    for key in ("source_ledger", "run_id", "reconciled_at"):
        value = required(provenance, key, str, "PRISMA-like run provenance").strip()
        if not value:
            raise ValueError(f"PRISMA-like run provenance: {key} must not be empty")
        provenance_values[key] = value
    rows = [
        ["Identified records", str(identification["total"])],
        ["Duplicates removed", str(identification["duplicates"])],
        ["Deduplicated records", str(identification["dedup"])],
        ["Records screened", str(screened["total"])],
        ["Promoted from screening", str(screened["promoted"])],
        ["Uncertain at screening", str(screened["uncertain"])],
        ["Excluded at screening", str(screened["excluded"])],
        ["Records sought", str(sought["total"])],
        ["Records assessed", str(sought["assessed"])],
        ["Awaiting assessment", str(sought["awaiting"])],
        ["Included records", str(assessed["included"])],
        ["Excluded at assessment", str(assessed["excluded"])],
    ]
    table = render_table({"caption": block.get("title", "Reconciled count flow"), "columns": ["Stage", "Count"], "rows": rows})
    source = esc(provenance_values["source_ledger"])
    run_id = esc(provenance_values["run_id"])
    reconciled_at = esc(provenance_values["reconciled_at"])
    return (
        f'{table}<p class="small"><strong>Count-model provenance:</strong> Source ledger: {source}; '
        f'run: {run_id}; reconciled: {reconciled_at}.</p>'
        '<p class="small"><strong>Evidence-status limit:</strong> This computation checks internal arithmetic only; '
        'it does not establish the truth or completeness of the source ledger.</p>'
    )


def render_link(block: dict) -> str:
    text = required(block, "text", str, "link block")
    href = safe_href(block.get("href"), "link block")
    return f'<p class="source-link"><a href="{esc(href)}" target="_blank" rel="noopener noreferrer">{esc(text)}</a></p>'


def render_block(block: dict) -> str:
    kind = required(block, "type", str, "section block")
    if kind == "paragraph":
        return f"<p>{esc(required(block, 'text', str, 'paragraph block'))}</p>"
    if kind == "list":
        return render_list(block.get("items"), bool(block.get("ordered")))
    if kind == "note":
        return f'<div class="note">{status_badge("State", block.get("state", "pending"))}<p>{esc(required(block, "text", str, "note block"))}</p></div>'
    if kind == "table":
        return render_table(block)
    if kind == "search_strategy":
        return render_search_strategy(block)
    if kind == "screening_audit":
        return render_screening_audit(block)
    if kind == "prisma_flow":
        return render_prisma_flow(block)
    if kind == "link":
        return render_link(block)
    raise ValueError(f"section block: unknown type {kind!r}")


def is_literature(tab: dict) -> bool:
    return "literature" in f"{tab.get('id', '')} {tab.get('label', '')}".lower()


def validate_literature_tab(tab: dict) -> None:
    names = [str(section.get("bookmark", "")).strip().lower() for section in tab["sections"]]
    if not names or names[0] != "search strategy" or len(names) != len(set(names)):
        raise ValueError("literature tab: Search strategy must be first and bookmarks unique")
    if "screening audit" in names and "results" in names and names.index("screening audit") > names.index("results"):
        raise ValueError("literature tab: Screening audit must precede Results when both are shown")
    if any(name in names for name in LITERATURE_ORDER[1:]):
        order = [name for name in names if name in LITERATURE_ORDER]
        if order != [name for name in LITERATURE_ORDER if name in names]:
            raise ValueError("literature tab: Search strategy → optional Screening audit → optional Results")


def validate_identifiers(tabs: list) -> None:
    tab_ids, section_ids, anchors = set(), set(), set()
    for tab in tabs:
        if not isinstance(tab, dict):
            raise ValueError("notebook tabs: every tab must be an object")
        tab_id = slug(tab.get("id"), "tab")
        if tab_id in tab_ids:
            raise ValueError(f"notebook tabs: duplicate tab id {tab_id!r}")
        tab_ids.add(tab_id)
        sections = required(tab, "sections", list, f"tab {tab_id}")
        for section in sections:
            if not isinstance(section, dict):
                raise ValueError(f"tab {tab_id}: every section must be an object")
            section_id = slug(section.get("id"), f"tab {tab_id} section")
            if section_id in section_ids:
                raise ValueError(f"notebook sections: duplicate section id {section_id!r}")
            section_ids.add(section_id)
            anchor = f"{tab_id}-{section_id}"
            if anchor in anchors:
                raise ValueError(f"notebook bookmarks: duplicate anchor {anchor!r}")
            anchors.add(anchor)


def render_tab(tab: dict, index: int) -> tuple[str, str]:
    tab_id = slug(tab.get("id"), "tab")
    label = required(tab, "label", str, f"tab {tab_id}")
    sections = required(tab, "sections", list, f"tab {tab_id}")
    if not sections:
        raise ValueError(f"tab {tab_id}: sections must not be empty")
    if is_literature(tab):
        validate_literature_tab(tab)
    button = (
        f'<button role="tab" id="tab-{esc(tab_id)}" aria-controls="panel-{esc(tab_id)}" '
        f'aria-selected="{str(index == 0).lower()}" tabindex="{0 if index == 0 else -1}">{esc(label)}</button>'
    )
    bookmarks, rendered_sections = [], []
    for section in sections:
        section_id = slug(section.get("id"), f"tab {tab_id} section")
        bookmark = required(section, "bookmark", str, f"section {section_id}")
        blocks = required(section, "blocks", list, f"section {section_id}")
        anchor = f"{tab_id}-{section_id}"
        bookmarks.append(f'<a href="#{esc(anchor)}">{esc(bookmark)}</a>')
        content = "".join(render_block(block) for block in blocks)
        if not content:
            content = '<p class="small">No records.</p>'
        rendered_sections.append(
            f'<section class="section" id="{esc(anchor)}"><h2>{esc(bookmark)}</h2>'
            f"{content}</section>"
        )
    panel = (
        f'<section role="tabpanel" id="panel-{esc(tab_id)}" aria-labelledby="tab-{esc(tab_id)}" tabindex="0">'
        f'<nav class="bookmarks" aria-label="{esc(label)} bookmarks">{"".join(bookmarks)}</nav>'
        f'<div class="panel-content"><details class="tab-provenance"><summary>Provenance</summary><div class="tab-status">{status_badge("Data", tab.get("data_status"))}{status_badge("Sources", tab.get("source_status"))}</div></details>'
        f'{"".join(rendered_sections)}</div></section>'
    )
    return button, panel


TAB_SCRIPT = """<script>
(function () {
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[role=tab]'));
  var panels = Array.prototype.slice.call(document.querySelectorAll('[role=tabpanel]'));
  var header = document.querySelector('.site-bar');
  function updateLayout() {
    document.documentElement.style.setProperty('--bar-height', header.offsetHeight + 'px');
    var nav = document.querySelector('[role=tabpanel]:not([hidden]) .bookmarks');
    document.documentElement.style.setProperty('--nav-height', nav ? nav.offsetHeight + 'px' : '0px');
    Array.prototype.forEach.call(document.querySelectorAll('.table-wrap'), function (wrap) {
      var hint = wrap.previousElementSibling;
      if (hint && hint.classList.contains('table-scroll-hint')) hint.hidden = wrap.scrollWidth <= wrap.clientWidth;
    });
  }
  function select(tab, moveFocus) {
    tabs.forEach(function (item) { var on = item === tab; item.setAttribute('aria-selected', on); item.tabIndex = on ? 0 : -1; });
    panels.forEach(function (panel) { panel.hidden = panel.id !== tab.getAttribute('aria-controls'); });
    if (moveFocus) tab.focus();
    updateLayout();
  }
  function activateLocation() {
    var id = location.hash.slice(1);
    var anchor = document.getElementById(id);
    var panel = anchor && anchor.closest('[role=tabpanel]');
    if (!panel) panel = document.getElementById('panel-' + id);
    if (!panel) return;
    select(document.getElementById(panel.getAttribute('aria-labelledby')), false);
    if (anchor && anchor !== panel) requestAnimationFrame(function () { anchor.scrollIntoView(); });
  }
  function selectTab(tab, moveFocus) {
    select(tab, moveFocus);
    history.replaceState(null, '', '#' + tab.getAttribute('aria-controls').slice(6));
    window.scrollTo(0, 0);
  }
  tabs.forEach(function (tab, index) {
    tab.addEventListener('click', function () { selectTab(tab, false); });
    tab.addEventListener('keydown', function (event) {
      var key = event.key, next = index;
      if (key === 'ArrowRight') next = (index + 1) % tabs.length;
      else if (key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
      else if (key === 'Home') next = 0; else if (key === 'End') next = tabs.length - 1; else return;
      event.preventDefault(); selectTab(tabs[next], true);
    });
  });
  tabs.forEach(function (tab, index) { if (index) document.getElementById(tab.getAttribute('aria-controls')).hidden = true; });
  window.addEventListener('hashchange', activateLocation);
  window.addEventListener('resize', updateLayout);
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(updateLayout).observe(header);
  activateLocation();
  updateLayout();
}());
</script>"""


def build(data: dict) -> str:
    if not isinstance(data, dict):
        raise ValueError("input must be a JSON object")
    check_safe_input(data)
    title = required(data, "title", str, "notebook")
    as_of = required(data, "as_of", str, "notebook")
    provenance = required(data, "provenance", list, "notebook")
    tabs = required(data, "tabs", list, "notebook")
    if not tabs:
        raise ValueError("notebook: tabs must not be empty")
    validate_identifiers(tabs)
    provenance_text = " · ".join(
        f"{item.get('label', 'Provenance')}: {item.get('value', '')}" for item in provenance if isinstance(item, dict)
    ) or "Provenance not recorded."
    rendered = [render_tab(tab, index) for index, tab in enumerate(tabs)]
    css = STYLESHEET.read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} — Research Notebook</title><style>{css}</style></head><body>
<a class="skip-link" href="#main-content">Skip to notebook content</a>
<header class="site-bar"><div class="site-bar-inner"><h1>{esc(title)} · research notebook</h1>
<div class="tabs" role="tablist" aria-label="Research notebook tabs">{"".join(item[0] for item in rendered)}</div></div></header>
<main id="main-content" tabindex="-1">{"".join(item[1] for item in rendered)}</main>
<footer class="footer"><details class="notebook-meta"><summary>Notebook provenance</summary><div class="meta"><span><strong>As of</strong> {esc(as_of)}</span><span><strong>Offline snapshot</strong></span></div>
<p class="provenance">{esc(provenance_text)}</p></details></footer>
{TAB_SCRIPT}</body></html>"""


class OfflineInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.findings: list[str] = []
        self.in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attribute_map = dict(attrs)
        for attribute in RESOURCE_ATTRIBUTES.get(tag.lower(), ()):
            if attribute_map.get(attribute):
                self.findings.append(f"automatic resource {tag.lower()}[{attribute}]")
        if attribute_map.get("style") and CSS_RESOURCE.search(attribute_map["style"]):
            self.findings.append(f"automatic CSS resource in {tag.lower()}[style]")
        if tag.lower() == "style":
            self.in_style = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "style":
            self.in_style = False

    def handle_data(self, data: str) -> None:
        if self.in_style and CSS_RESOURCE.search(data):
            self.findings.append("automatic CSS resource")


def check_offline(document: str) -> list[str]:
    """Find automatic resource loads while allowing ordinary http(s) anchors."""
    inspector = OfflineInspector()
    inspector.feed(document)
    inspector.close()
    return inspector.findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="input JSON file")
    parser.add_argument("--out", required=True, type=Path, help="output HTML file")
    args = parser.parse_args(argv)
    try:
        document = build(json.loads(args.data.read_text(encoding="utf-8")))
        findings = check_offline(document)
        if findings:
            raise ValueError(f"offline contract failed: {', '.join(findings)}")
        args.out.write_text(document, encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out} ({len(document.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
