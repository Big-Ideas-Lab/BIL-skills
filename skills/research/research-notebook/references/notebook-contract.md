# Research notebook contract

The renderer accepts a local JSON snapshot and produces an offline HTML notebook. It does not query, fetch, or verify sources.

## Required structure

```json
{
  "title": "Project title",
  "as_of": "YYYY-MM-DD",
  "provenance": [{"label": "Record basis", "value": "Local protocol register, revision 3"}],
  "tabs": [{
    "id": "overview",
    "label": "Overview",
    "data_status": "current",
    "source_status": "unapproved",
    "sections": [{"id": "scope", "bookmark": "Scope", "blocks": []}]
  }]
}
```

Tab and section `id` values are stable lowercase slugs. Every tab ID and every section ID must be unique across the notebook; the renderer derives one unique local bookmark anchor from each tab/section pair. `data_status` and `source_status` are preserved in a collapsed provenance disclosure; preferred values are `current`, `pending`, `proposed`, `unapproved`, `invalidated`, and `historical`. If either status is omitted, its disclosure renders as `pending`; omission never implies `current`. The main reader view is a summary of actual records, not a log of approvals or unexecuted workflow steps.

Each section's `bookmark` is the only heading the renderer gives that section. The tab label is not repeated as a panel heading. Available block types are:

- `paragraph`: `{ "type": "paragraph", "text": "…" }`
- `list`: `{ "type": "list", "items": ["…"], "ordered": false }`
- `note`: `{ "type": "note", "state": "pending", "text": "…" }`
- `table`: `{ "type": "table", "caption": "…", "columns": ["…"], "rows": [["…"]] }`
- `search_strategy`: ordered `sources` and `queries`, then one verbatim `screening_instruction` string (full candidate prompt including the question, stage-specific gates, decisions, and evidence rules), displayed only in a collapsed dropdown. The prompt string must be the one the screening executor will use after protocol approval, not a paraphrase or a separately assembled list.
- `screening_audit`: a reproducible `sample_definition`, observed `sample_result`, and `checkpoint`; omit the block and bookmark until observations exist.
- `link`: `{ "type": "link", "text": "Open source record", "href": "https://example.org/record/123" }`; `href` must be an absolute `http` or `https` URL. It renders a user-clickable source anchor with escaped text and attributes, `target="_blank"`, and `rel="noopener noreferrer"`.
- `prisma_flow`: a structured `counts` object plus `run_provenance`, as described below

All strings are escaped. Fields named `participant`, `patient`, `subject`, `account`, or their identifier variants are rejected. Ordinary text can mention a URL but cannot create markup; only a `link` block creates an anchor, and unsafe schemes such as `javascript:` are rejected. This is a practical guardrail, not a substitute for reviewing the input for sensitive data.

## Literature tabs

A literature tab starts with `Search strategy`. `Screening audit` and `Results` are optional until observed data exist; if both appear, the audit must precede results. The search block shows sources/routes first, exact search queries second, and a collapsed screening instruction last. Store one complete instruction string and pass that exact approved version to the screening executor later; rendering a draft is not authorization to execute it. Keep approval/limits/stopping decisions in the protocol record rather than printing repeated process notes and fabricated blank flows in the notebook. The renderer is not a protocol approval system.

`screening_audit` renders a researcher quality-control checkpoint only after actual observations are recorded. A reproducible blinded 20-record sample can be displayed; `0/20` is not a false-negative-rate estimate or guarantee. This audit display does not alter screening autonomy or inclusion rules.

The optional PRISMA-like flow is rendered only from this complete model; a `stages` array or `run_status` self-attestation is rejected:

```json
{
  "type": "prisma_flow",
  "title": "Reconciled count flow",
  "counts": {
    "identification": {"total": 120, "dedup": 110, "duplicates": 10},
    "screened": {"total": 110, "promoted": 80, "uncertain": 5, "excluded": 25},
    "sought": {"total": 80, "assessed": 75, "awaiting": 5},
    "assessed": {"total": 75, "included": 40, "excluded": 35}
  },
  "run_provenance": {
    "source_ledger": "local-screening-ledger-v3",
    "run_id": "screening-run-2026-10-29",
    "reconciled_at": "2026-10-29"
  }
}
```

All counts must be non-negative integers and the renderer verifies these arithmetic invariants: `identification = dedup + duplicates`; `screened = promoted + uncertain + excluded`; `sought = assessed + awaiting`; and `assessed = included + excluded`. It also requires non-empty source-ledger, run-ID, and reconciliation-date provenance. This computation proves internal arithmetic only; it does not establish the truth or completeness of the source ledger. Never supply illustrative counts as a project flow; leave a pending real notebook without numeric flow. Fictional counts belong only in clearly marked test fixtures.

## Output contract

The HTML embeds its stylesheet and makes no automatic resource requests: remote images, scripts, styles, fonts, iframes, CSS imports, and CSS URLs are forbidden. User-clickable `http`/`https` anchors from `link` blocks are allowed because they do not load until the user activates them. Top tabs use accessible tab and tabpanel semantics, support arrow keys, Home, and End, and leave all content readable when JavaScript is unavailable. Every panel uses the shared excursion-notebook layout, with a sticky masthead, teal active tabs, a desktop bookmark sidebar and a navy mobile bookmark strip. Direct links to a section activate its parent tab. Tables have captions, column headers, rounded focusable scroll regions, a mobile cue shown only when their content overflows, and print-safe borders. Keep the notebook identity/project title visible on mobile and prevent a wide table from enlarging its parent grid or document; verify both page width and inner scroll travel in the rendered artifact.
