import importlib.util
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


PACKAGE = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, PACKAGE / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = load("check_diagram")
examples = load("render_examples")


def svg(content):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 500">{content}</svg>'


def codes(content):
    return {i["code"] for i in checker.check(svg(content))["issues"]}


class DiagramChecks(unittest.TestCase):
    def test_crossing_return_channels_are_reported(self):
        source = '<path id="a" class="edge" d="M50,50 H300 V350 H50"/><path id="b" class="edge" d="M100,100 H400 V400 H100"/>'
        report = checker.check(svg(source))
        self.assertFalse(report["ok"])
        crossing = next(i for i in report["issues"] if i["code"] == "edge_crossing")
        self.assertEqual(crossing["point"], [300, 100])
        self.assertIn("#a", crossing["path"])
        self.assertTrue(crossing["fix"])

    def test_explicit_junction_endpoints_are_not_crossings(self):
        self.assertNotIn("edge_crossing", codes('<path class="edge" d="M0,50 H100"/><path class="edge" d="M200,50 H100"/><path class="edge" d="M100,50 V200"/>'))

    def test_overlapping_independent_routes_need_review(self):
        self.assertIn("edge_overlap", codes('<path class="edge" d="M20,50 H150"/><path class="edge" d="M80,50 H200"/>'))

    def test_short_final_elbow_is_flagged(self):
        source = '<defs><marker id="arrow"/></defs><path class="edge" d="M50,50 V200 H55" marker-end="url(#arrow)"/>'
        self.assertIn("short_entry", codes(source))

    def test_path_through_card_and_card_overlap_are_reported(self):
        source = '<rect id="card" class="card" x="100" y="100" width="100" height="80"/><rect class="card" x="150" y="100" width="100" height="80"/><path class="edge" d="M20,140 H300"/>'
        self.assertTrue({"edge_through_card", "card_overlap"} <= codes(source))
        self.assertNotIn("edge_through_card", codes('<rect class="card" x="100" y="100" width="100" height="80"/><path class="edge" d="M20,140 H100"/>'))
        grouped = '<g id="workflow"><rect class="card" x="100" y="100" width="100" height="80"/><rect class="card" x="150" y="100" width="100" height="80"/></g>'
        self.assertIn("card_overlap", codes(grouped))

    def test_label_distance_is_measured_against_its_own_edge(self):
        source = '<path id="a" class="edge" d="M20,100 H400"/><path id="b" class="edge" d="M20,300 H400"/><text class="edge-label" data-edge-label="a" x="200" y="285">读取配置</text>'
        self.assertIn("distant_label", codes(source))
        self.assertNotIn("distant_label", codes(source.replace('y="285"', 'y="85"')))

    def test_overlapping_different_edge_labels_trigger_warning(self):
        source = ('<path id="a" class="edge" d="M20,438 H400"/>'
                  '<path id="b" class="edge" d="M20,458 H400"/>'
                  '<text id="first-label" class="edge-label" data-edge-label="a" x="216" y="424">继续处理</text>'
                  '<text id="second-label" class="edge-label" data-edge-label="b" '
                  'x="340" y="444" text-anchor="end">还有批次：处理下一批</text>')
        result = checker.check(svg(source))
        self.assertTrue(result["ok"], result)
        self.assertEqual([(issue["code"], issue["severity"], issue["path"]) for issue in result["issues"]],
                         [("text_overlap", "warning", "svg[1]/#first-label, svg[1]/#second-label")])

    def test_edge_label_overlapping_card_title_triggers_warning(self):
        source = ('<path id="a" class="edge" d="M20,114 H400"/>'
                  '<rect class="card" x="170" y="80" width="140" height="32"/>'
                  '<text class="node-title" x="180" y="100">任务编排</text>'
                  '<text class="edge-label" data-edge-label="a" x="225" y="100">提交任务</text>')
        self.assertIn(("text_overlap", "warning"),
                      {(issue["code"], issue["severity"]) for issue in checker.check(svg(source))["issues"]})

    def test_multiline_label_on_same_edge_does_not_trigger_text_overlap(self):
        source = ('<path id="a" class="edge" d="M20,114 H400"/>'
                  '<text class="edge-label edge-operation" data-edge-label="a" x="180" y="80">读取通用配置</text>'
                  '<text class="edge-label" data-edge-label="a" x="180" y="100">配置接口（只读）</text>')
        self.assertNotIn("text_overlap", codes(source))
        self.assertIn("text_overlap", codes(source.replace('y="80"', 'y="90"')))

    def test_unbound_label_and_unsupported_geometry_are_disclosed(self):
        source = '<path class="edge" d="M20,100 Q100,20 200,100"/><g transform="translate(10 20)"><rect class="card" x="20" y="20" width="50" height="50"/></g><text class="edge-label" x="30" y="40">说明</text>'
        report = checker.check(svg(source))
        self.assertEqual(report["coverage"]["checked_edges"], 0)
        self.assertEqual(report["coverage"]["skipped"], 3)
        self.assertTrue({"unsupported_geometry", "unsupported_transform", "unbound_label"} <= {i["code"] for i in report["issues"]})
        self.assertTrue(report["manual_checks"])

    def test_references_and_duplicate_ids_across_figures(self):
        report = checker.check(svg('<path id="a" class="edge" d="M0,0 H50" marker-end="url(#missing)"/>') + svg('<text id="a"/>'))
        self.assertFalse(report["ok"])
        self.assertTrue({"missing_reference", "duplicate_id"} <= {i["code"] for i in report["issues"]})

    def test_bad_input_and_outside_geometry_are_visible(self):
        self.assertFalse(checker.check('<svg><broken></svg>')["ok"])
        self.assertIn("edge_outside", codes('<path class="edge" d="M20,20 H600"/>'))
        for coords in ('x2="nan" y2="30"', 'x2="100" y2="100"'):
            self.assertIn("unsupported_geometry", codes(f'<line class="edge" x1="0" y1="0" {coords}/>'))

    def test_examples_have_no_geometry_diagnostics(self):
        for layout in examples.LAYOUTS:
            with self.subTest(layout=layout):
                report = checker.check(examples.render(layout))
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["issues"], [])
                if layout != "palette":
                    self.assertGreater(report["coverage"]["checked_labels"], 0)

    def test_template_and_examples_pass_check_without_meta_captions(self):
        assets = PACKAGE / "assets"
        pages = [assets / "architecture-template.html", *sorted((assets / "examples").glob("*.html"))]
        self.assertEqual({page.stem for page in pages[1:]}, set(examples.LAYOUTS))
        for page in pages:
            with self.subTest(page=page.name):
                source = page.read_text(encoding="utf-8")
                result = checker.check(source)
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["issues"], [])
                self.assertEqual(result["coverage"]["skipped"], 0)
                if page.stem in {"layered", "nested"}:
                    caption = re.search(r"<figcaption>(.*?)</figcaption>", source, re.S).group(1)
                    meta_captions = ("入口用琥珀色", "入口用黄色") if page.stem == "layered" else ("子模块使用卡片背景",)
                    for meta_caption in meta_captions:
                        self.assertNotIn(meta_caption, caption)

    def test_card_uses_the_node_tint(self):
        node = examples.Node("n", (0, 0, 100, 80), "module-review", "标题", ["正文"], tinted=True)
        self.assertIn('class="card card-tinted"', examples.card(node))

    def test_multi_view_omits_redundant_step_labels(self):
        self.assertNotIn("继续处理", examples.render("multi-view"))

    def test_nested_omits_color_inheritance_labels(self):
        self.assertNotIn("继承外层主色", examples.render("nested"))

    def test_template_adapter_uses_green(self):
        template = (PACKAGE / "assets/architecture-template.html").read_text(encoding="utf-8")
        declarations = re.search(r"\.module-adapter\s*\{([^}]*)\}", template).group(1)
        self.assertRegex(declarations, r"--module-color:\s*var\(--green\)")
        self.assertNotIn("var(--teal)", declarations)

    def test_palette_compares_all_colors_with_equal_sample_geometry(self):
        page = checker.ET.fromstring(re.search(r"<svg\b.*?</svg>", examples.render("palette"), re.S).group())
        samples = [g for g in page.iter("{http://www.w3.org/2000/svg}g")
                   if g.get("id", "").startswith("palette-")]
        self.assertEqual([g.get("id") for g in samples],
                         [f"palette-{color}" for color in ("yellow", "pink", "blue", "purple", "green", "teal", "grey")])
        self.assertIn("--module-text:var(--yellow-text);", samples[0].get("style"))
        for group in samples[1:]:
            self.assertNotIn("--module-text:", group.get("style"))
        geometry = []
        for group in samples:
            rects = group.findall("{http://www.w3.org/2000/svg}rect")
            self.assertEqual(len(rects), 3)
            x, y = float(rects[0].get("x")), float(rects[0].get("y"))
            geometry.append([(float(r.get("x")) - x, float(r.get("y")) - y,
                              float(r.get("width")), float(r.get("height"))) for r in rects])
        self.assertTrue(all(sample == geometry[0] for sample in geometry))

    def test_template_tokens(self):
        template = (PACKAGE / "assets/architecture-template.html").read_text(encoding="utf-8")
        for token in ("--red-bg", "--red-chip", "--orange-bg", "--orange-chip", "--gold", "--gold-bg", "--gold-chip"):
            self.assertNotIn(token, template)
        for token in ("--yellow", "--yellow-text", "--yellow-bg", "--yellow-chip", "--pink", "--pink-bg", "--pink-chip"):
            self.assertIn(token, template)

        style = re.search(r"<style>(.*?)</style>", template, re.S).group(1)
        style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
        sizes = {float(size) for size in re.findall(r"font-size\s*:\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+))px\b", style)}
        self.assertTrue(sizes <= {12, 14, 16, 20, 24}, sizes)

        for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", style):
            with self.subTest(selector=selector.strip()):
                if re.search(r"\.(?:module|perspective)-[\w-]+", selector):
                    self.assertNotRegex(declarations, r"var\(\s*--(?:red|orange)\b")
                edge_selectors = set(re.findall(r"\.k-[\w-]+", selector))
                if edge_selectors - {".k-fail"}:
                    edge_colors = re.findall(r"--edge:\s*([^;]+)", declarations)
                    self.assertTrue(edge_colors)
                    for color in edge_colors:
                        self.assertIn(color.strip(), {"var(--edge-strong)", "var(--line-strong)"})

    def test_template_and_examples_place_legends_outside_figure_panels(self):
        class LegendParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.figure_depth = 0
                self.legend_locations = []

            def handle_starttag(self, tag, attrs):
                if tag == "figure":
                    self.figure_depth += 1
                if "legend" in dict(attrs).get("class", "").split():
                    self.legend_locations.append(self.figure_depth)

            def handle_endtag(self, tag):
                if tag == "figure":
                    self.figure_depth -= 1

        pages = {"template": (PACKAGE / "assets/architecture-template.html").read_text()}
        pages.update((layout, examples.render(layout)) for layout in examples.LAYOUTS)
        for name, page in pages.items():
            with self.subTest(page=name):
                parser = LegendParser()
                parser.feed(page)
                self.assertEqual(parser.legend_locations, [0])

    def test_endpoints_and_label_candidate_follow_node_movement(self):
        for dx in (0, 80):
            start = examples.port((20 + dx, 20, 100, 80), "bottom")
            end = examples.port((20 + dx, 220, 100, 80), "top")
            markup = examples.edge("relation", start, end, label=("读取结果",))
            element = checker.ET.fromstring(svg(markup))
            path, label = list(element)
            self.assertEqual(checker.points(path), [(70 + dx, 100), (70 + dx, 220)])
            self.assertEqual(float(label.get("x")), 86 + dx)
            self.assertEqual(float(label.get("y")), 160)

    def test_label_candidate_uses_long_run_not_terminal_stub(self):
        self.assertEqual(examples.label_anchor([(20, 30), (20, 200), (250, 200), (250, 180)], 2), (135, 166, "middle"))

    def test_cli_reports_failure_and_generator_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            broken = target / "broken.svg"
            broken.write_text(svg('<path class="edge" d="M0,50 H200"/><path class="edge" d="M100,0 V100"/>'))
            result = subprocess.run([sys.executable, "-B", str(PACKAGE / "scripts/check_diagram.py"), str(broken)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn('"edge_crossing"', result.stdout)
            command = [sys.executable, "-B", str(PACKAGE / "scripts/render_examples.py"), "--outdir", str(target)]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            first = (target / "layered.html").read_bytes()
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual((target / "layered.html").read_bytes(), first)


if __name__ == "__main__":
    unittest.main()
