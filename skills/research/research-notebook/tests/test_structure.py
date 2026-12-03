import json
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import validate


class Semantics(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append(dict(attrs))


class ResearchNotebookTests(unittest.TestCase):
    def example_data(self):
        return json.loads((validate.ROOT / "templates" / "notebook.example.json").read_text())

    def reconciled_count_block(self):
        fixture = validate.ROOT / "tests" / "fixtures" / "reconciled-count-fixture.json"
        return json.loads(fixture.read_text())

    def test_package_validator(self):
        self.assertEqual(validate.main(), 0)

    def test_example_parses_and_has_tab_semantics(self):
        document = validate.check_example()
        parser = Semantics(); parser.feed(document); parser.close()
        self.assertIn("html", parser.tags)
        tablists = [attrs for attrs in parser.attrs if attrs.get("role") == "tablist"]
        tabs = [attrs for attrs in parser.attrs if attrs.get("role") == "tab"]
        panels = [attrs for attrs in parser.attrs if attrs.get("role") == "tabpanel"]
        self.assertEqual(len(tablists), 1)
        self.assertEqual(len(tabs), len(panels))
        self.assertTrue(all(tab.get("aria-controls") for tab in tabs))
        self.assertTrue(all(panel.get("aria-labelledby") for panel in panels))
        self.assertGreaterEqual(len([a for a in parser.attrs if a.get("aria-label", "").endswith("bookmarks")]), 2)
        self.assertEqual(document.count("<h2>"), 5)
        self.assertNotIn("<h2>Overview</h2>", document)

    def test_output_has_no_external_dependencies(self):
        builder = validate.load_builder()
        document = validate.check_example()
        self.assertEqual(builder.check_offline(document), [])
        self.assertNotIn("<link", document.lower())
        self.assertNotIn(" src=", document.lower())
        self.assertIn("ArrowRight", document)
        self.assertIn("<style>", document)

    def test_table_scroll_frame_is_keyboard_focusable_and_hints_only_on_overflow(self):
        document = validate.check_example()
        self.assertIn('class="table-wrap" tabindex="0" role="region"', document)
        self.assertIn('class="table-scroll-hint" hidden', document)
        self.assertIn("hint.hidden = wrap.scrollWidth <= wrap.clientWidth", document)
        self.assertIn("requestAnimationFrame(updateTableHints)", document)
        self.assertIn("window.addEventListener('resize', updateTableHints)", document)
        self.assertIn(".table-wrap { min-width: 0; width: 100%; max-width: 100%; overflow-x: auto", document)

    def test_literature_order_is_enforced(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"][1]["sections"][0]["bookmark"] = "Results"
        with self.assertRaises(ValueError):
            builder.build(data)
        data = self.example_data()
        literature = data["tabs"][1]
        literature["sections"].pop(1)  # No audit observation: do not print a placeholder audit.
        document = builder.build(data)
        self.assertNotIn('id="literature-screening-audit"', document)
        literature["sections"].pop(1)  # Search strategy alone is also valid.
        builder.build(data)

    def test_search_strategy_orders_routes_queries_and_one_verbatim_collapsed_screening_instruction(self):
        builder = validate.load_builder()
        data = self.example_data()
        instruction = data["tabs"][1]["sections"][0]["blocks"][0]["screening_instruction"]
        document = builder.build(data)
        search = document[document.index('id="literature-search-strategy"'):]
        self.assertLess(search.index("Sources and routes"), search.index("Exact search queries"))
        self.assertLess(search.index("Exact search queries"), search.index("Screening agent instruction"))
        self.assertIn('<h3 class="screening-instruction-heading">Screening agent instruction</h3>', search)
        self.assertIn('<details class="screening-instruction"><summary>View exact prompt and gates</summary>', search)
        self.assertIn(instruction, search)
        self.assertNotIn("Protocol gate.", search)
        data["tabs"][1]["sections"][0]["blocks"][0].pop("screening_instruction")
        with self.assertRaises(ValueError):
            builder.build(data)

    def test_screening_audit_requires_an_observed_sample_result(self):
        builder = validate.load_builder()
        data = self.example_data()
        audit = data["tabs"][1]["sections"][1]["blocks"][0]
        audit.pop("sample_result")
        with self.assertRaises(ValueError):
            builder.build(data)

    def test_source_link_is_clickable_and_does_not_violate_offline_contract(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"][0]["sections"][0]["blocks"].append({
            "type": "link", "text": "Open <source> record", "href": "https://example.org/source-records/materials-001?state=pending&v=1"
        })
        document = builder.build(data)
        self.assertIn('href="https://example.org/source-records/materials-001?state=pending&amp;v=1"', document)
        self.assertIn("Open &lt;source&gt; record", document)
        self.assertIn('target="_blank" rel="noopener noreferrer"', document)
        self.assertEqual(builder.check_offline(document), [])

    def test_offline_check_allows_anchors_but_detects_automatic_resources(self):
        builder = validate.load_builder()
        self.assertEqual(builder.check_offline('<a href="https://example.org/record">record</a>'), [])
        findings = builder.check_offline('<img src="https://example.org/image.png"><style>@import url(https://example.org/style.css);</style>')
        self.assertIn("automatic resource img[src]", findings)
        self.assertIn("automatic CSS resource", findings)

    def test_unsafe_link_and_participant_input_are_rejected(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"][0]["sections"][0]["blocks"].append({
            "type": "link", "text": "Unsafe", "href": "javascript:alert(1)"
        })
        with self.assertRaises(ValueError):
            builder.build(data)
        data = self.example_data()
        data["tabs"][0]["sections"][0]["participant_id"] = "x"
        with self.assertRaises(ValueError):
            builder.build(data)

    def test_prisma_requires_reconciled_count_model_and_provenance(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"][1]["sections"][2]["blocks"].append({
            "type": "prisma_flow", "title": "Illustration", "stages": [{"label": "Found", "count": 3}]
        })
        with self.assertRaises(ValueError):
            builder.build(data)

    def test_prisma_accepts_only_arithmetically_reconciled_fixture_counts(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"][1]["sections"][2]["blocks"].append(self.reconciled_count_block())
        document = builder.build(data)
        self.assertIn("Fictional aggregate count fixture — test only", document)
        self.assertIn("This computation checks internal arithmetic only", document)
        for group, fields in {
            "identification": ("total", "dedup", "duplicates"),
            "screened": ("total", "promoted", "uncertain", "excluded"),
            "sought": ("total", "assessed", "awaiting"),
            "assessed": ("total", "included", "excluded"),
        }.items():
            for field in fields:
                with self.subTest(group=group, field=field):
                    invalid = self.example_data()
                    flow = self.reconciled_count_block()
                    flow["counts"][group][field] += 1
                    invalid["tabs"][1]["sections"][2]["blocks"].append(flow)
                    with self.assertRaises(ValueError):
                        builder.build(invalid)

    def test_ids_are_unique_and_missing_statuses_render_pending(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"].append({
            "id": "overview", "label": "Duplicate", "sections": [
                {"id": "other", "bookmark": "Other", "blocks": []}
            ]
        })
        with self.assertRaises(ValueError):
            builder.build(data)
        data = self.example_data()
        data["tabs"][1]["sections"][2]["id"] = "scope"
        with self.assertRaises(ValueError):
            builder.build(data)
        data = self.example_data()
        data["tabs"][0].pop("data_status")
        data["tabs"][0].pop("source_status")
        document = builder.build(data)
        self.assertIn("Data: pending", document)
        self.assertIn("Sources: pending", document)

    def test_custom_status_text_is_preserved(self):
        builder = validate.load_builder()
        data = self.example_data()
        data["tabs"][0]["data_status"] = "reviewed locally"
        self.assertIn("Data: reviewed locally", builder.build(data))


if __name__ == "__main__":
    unittest.main()
