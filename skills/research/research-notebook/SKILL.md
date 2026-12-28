---
name: research-notebook
description: Render a reusable offline research notebook from structured input.
disable-model-invocation: false
argument-hint: "What project notebook should be rendered from your structured research record?"
---

# Research notebook

Render a long-lived, inspectable **Research Notebook** as one self-contained HTML file. It is a domain-neutral presentation layer for a project's tabs, bookmarks, evidence states, provenance, and concise records. It is not a replacement for `research-topic-report` or `literature-evidence-synthesis`.

Use this skill when a project needs a re-renderable notebook with user-defined top tabs and section bookmarks. Do not use it to retrieve sources, decide scientific inclusion, screen literature, choose a research direction, or make findings current. Those literature and scientific decisions belong to `literature-evidence-synthesis`; this skill only renders their recorded state.

## Inputs and outputs

Prepare a JSON document following [`references/notebook-contract.md`](references/notebook-contract.md). Required top-level fields are `title`, `as_of`, `provenance`, and `tabs`. Each tab defines an arbitrary `label`, `data_status`, `source_status`, and ordered `sections`; each section has one bookmark name and concise blocks.

Inputs must contain aggregate or otherwise non-participant-level information only. Do not put participant, patient, subject, account, or other row-level personal data in the JSON. The `link` block is the only way to render a clickable source or paper locator: it accepts an absolute `http` or `https` URL and renders it as a safe user-initiated anchor. Do not include embeds, live feeds, or third-party resources: the notebook is a static snapshot.

Render it with Python 3.9+ and no dependencies:

```bash
python3 scripts/build_notebook.py --data templates/notebook.example.json --out research-notebook.html
```

The output is one offline HTML file with embedded CSS and a small self-contained tab controller. It has no external requests.

## Workflow

1. Record the project title, `as_of` date, and provenance before assembling the notebook. Treat these as a snapshot, not an assertion that every tab is current.
2. Define the project's tabs and ordered bookmarks. Keep each section concise; put detailed records in rounded, horizontally scrollable tables rather than duplicating a panel heading in its content. Follow the shared chrome of Free-Living Glucose Excursion Detection: a compact project-title masthead, sticky tabs with a teal active indicator, a section sidebar on desktop, and a navy bookmark strip on mobile. Keep the project identity above tabs at narrow widths. Do not give the wordmark a large competing badge.
3. Preserve data/source state in structured input and precise provenance. Use `proposed` or `unapproved` before approval, `pending` for incomplete work, `invalidated` or `historical` for superseded records, and `current` only after the project has met its promotion checkpoint. The reader-facing notebook summarizes research records and results, not the assistant's in-progress commentary: avoid repeating `PROPOSED`, `not run`, or unresolved decisions in headings, diagrams, and every row. Keep consequential limitations clear without presenting an unperformed run as current evidence.
4. For a literature tab, put **Search strategy** first; inside it, show **Sources/routes → Exact search queries → a collapsed Screening agent instruction**. The screening instruction must be one exact, versioned prompt including the question, stage-specific exclusion gates, decision options, and evidence/ambiguity rules—not a paraphrased search-agent question. Show a **Screening audit** only when there are actual audit observations; keep a pre-run sample plan in the protocol, not as filler in the notebook. When an audit exists, place it before **Results**. The researcher QC sample checkpoint must precede promoting v3 results to `current`; a `0/20` sample is not a false-negative-rate guarantee. Render PRISMA-like values only with a structured reconciled count model and source-ledger/run provenance; otherwise omit the flow. Arithmetic reconciliation establishes only internal consistency, not source truth.
5. Run the builder and validate the package:

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests
```

6. Inspect the generated HTML at desktop and narrow widths, including a populated wide table. Verify the notebook identity and project title remain visible at mobile widths; tab and bookmark labels fit with at least 44px targets; a table stays inside a rounded, keyboard-focusable scroll region rather than expanding its parent grid or document; and a visible cue explains horizontal scrolling where needed. Measure document `scrollWidth` against viewport width and verify the table itself can scroll. Check keyboard tab operation, visible focus, status labels, and print output. A screenshot of cut-off columns alone cannot distinguish contained scrolling from broken page overflow; confirm both in the DOM. Rendering does not validate the underlying research decisions.

## Safe states

- Pending, unapproved, invalidated, and historical records retain precise provenance in the data model; do not silently relabel them current. In the reader view, show a concise status only where its absence would misrepresent evidence (for example, label an old methods catalog as prior scoping).
- Do not render a planned screening audit or placeholder PRISMA flow as if it were a notebook result. A literature tab can omit the audit and Results bookmarks until there are actual observations; if prior-scoping results are shown, label their provenance and do not imply a new search produced them.
- Do not fabricate PRISMA-like counts, citations, search results, or provenance to populate a notebook. A test fixture may be fictional only when it is clearly marked test-only and is never presented as a project record.
- Each tab and section ID must be unique. Omitted data or source status renders visibly as `pending`; do not infer `current` from an absent field.
- This skill must not reinterpret the literature skill's autonomous Laya-screening mandate or its unresolved 2026-09-29 invalidation decision. A notebook may record a neutral audit checkpoint only.

## References

- [`references/notebook-contract.md`](references/notebook-contract.md) — input schema, allowed blocks, literature-tab safeguards, and output contract.
