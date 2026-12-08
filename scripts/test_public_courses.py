"""Privacy boundary and navigation regressions for the public course export."""
import re
import subprocess
import sys
from pathlib import Path
import unittest
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from build_public_courses import COURSE_REDIRECTS, COURSES, DEEP, LABS, STAGES, TERMS

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r"""(?ix)
    /Users/|/home/[a-z]+/|https?://(?:localhost|127\.0\.0\.1)\b
    |(?:https?://[^/"'\s]+)?\b(?:qunhequnhe|kujiale|aihom\.ai)\b
    |\b(?:COOAI|HUXING)-\d+|\b(?:Kaptain|Coops|TDDL)\b
    |internal-concepts|src/main/java|\b(?:ai-native-service|auto-layout-service|kuai-service-(?:py|front))\b
    |\b(?:password|secret|api[_-]?key|access[_-]?token)\s*[:=]
    |\b(?:BEGIN [A-Z ]*PRIVATE KEY|AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,})\b
""")
ALLOWED_EXTERNAL_HOSTS = {"www.zhongxin.website", "github.com"}


class PublicCoursesTest(unittest.TestCase):
    def test_public_export_inventory_and_links(self):
        for slug, _, _, _, lessons in COURSES:
            with self.subTest(course=slug):
                expected = {"lessons/index.html", *(f"lessons/{item[0]}.html" for item in lessons)}
                files = {p.relative_to(ROOT / slug).as_posix() for p in (ROOT / slug).rglob("*") if p.is_file()}
                redirects = {path.removeprefix(f"/{slug}/") for path in COURSE_REDIRECTS if path.startswith(f"/{slug}/")}
                self.assertEqual(files, expected | redirects | {f"examples/{LABS[slug][0]}"}, "Course roots should contain only the public export and explicit redirects")
                for path in redirects:
                    self.assertIsNone(FORBIDDEN.search((ROOT / slug / path).read_text(encoding="utf-8")), path)
                self.assertEqual(set(TERMS[slug]), {lesson[0] for lesson in lessons})
                self.assertEqual(set(DEEP[slug]), {lesson[0] for lesson in lessons})
                sequence = [item[0] + ".html" for item in lessons]
                for path in expected:
                    f = ROOT / slug / path
                    raw = f.read_text(encoding="utf-8")
                    decoded = unquote(raw)
                    self.assertIsNone(FORBIDDEN.search(decoded), f"Sensitive pattern in {slug}/{path}")
                    soup = BeautifulSoup(raw, "html.parser")
                    self.assertEqual(len(soup.find_all("h1")), 1)
                    self.assertEqual(soup.select_one(".masthead nav [aria-current]")["href"], "/lab/")
                    self.assertEqual(soup.select_one('link[rel="canonical"]')["href"], f"https://www.zhongxin.website/{slug}/{path}")
                    self.assertEqual(len(soup.select('script[id="site-analytics"]')), 1)
                    self.assertTrue(soup.select_one(".public-course"))
                    self.assertNotRegex(soup.get_text(), r"无需账号|公司环境|无需访问公司|真实账号")
                    if path == "lessons/index.html":
                        self.assertEqual(
                            [tile["data-lesson"] for tile in soup.select(".lesson-tile")],
                            [lesson[0] for lesson in lessons],
                        )
                        self.assertEqual(
                            [stage["id"] for stage in soup.select(".map .stage")],
                            ["stage-" + stage_id for stage_id, *_ in STAGES[slug]],
                        )
                        self.assertGreater(len(lessons), 8)
                    else:
                        self.assertGreaterEqual(len(soup.select(".course-flow li")), 3)
                        self.assertGreaterEqual(len(soup.select(".code-notes > div")), 3)
                        self.assertGreaterEqual(len(soup.select(".failure-card")), 2)
                        self.assertGreaterEqual(len(soup.select(".course-assertions li")), 3)
                        self.assertGreaterEqual(len(soup.select_one("#code-walkthrough pre code").get_text().splitlines()), 15)
                        position = sequence.index(f.name)
                        previous = soup.select_one('.pagination [rel="prev"]')
                        following = soup.select_one('.pagination [rel="next"]')
                        self.assertEqual(previous["href"] if previous else None, sequence[position - 1] if position else None)
                        self.assertEqual(following["href"] if following else None,
                                         sequence[position + 1] if position + 1 < len(sequence) else None)
                    for node in soup.select("[href], [src]"):
                        link = urlsplit(node.get("href") or node.get("src"))
                        if link.scheme == "mailto":
                            self.assertEqual(link.path, "490336534@qq.com")
                            continue
                        if link.netloc:
                            self.assertIn(link.netloc, ALLOWED_EXTERNAL_HOSTS)
                        elif link.path:
                            target = (ROOT if link.path.startswith("/") else f.parent) / unquote(link.path.lstrip("/"))
                            if target.is_dir():
                                target /= "index.html"
                            self.assertTrue(target.is_file(), f"{f.name} refers to missing {link.path}")
                        elif link.fragment:
                            self.assertIsNotNone(soup.find(id=link.fragment), f"Missing anchor in {f.name}")

    def test_public_sources_are_clean(self):
        for rel in ("scripts/course_curriculum.py", "scripts/course_code_walkthroughs.py", "scripts/course_roomlab_extension.py", "scripts/course_caselab_extension.py", "scripts/course_learning_paths.py", "scripts/course_extra_workshops.py", "scripts/build_public_courses.py", "js/public-courses.js"):
            self.assertIsNone(FORBIDDEN.search((ROOT / rel).read_text(encoding="utf-8")), rel)

    def test_grounding_example_rechecks_the_active_revision(self):
        page = ROOT / "teaching-aihom/lessons/retrieval-grounding.html"
        soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        code = soup.select_one("#code-walkthrough pre code").get_text()
        scope = {}
        exec(compile(code, str(page), "exec"), scope)
        retrieve, audit = scope["retrieve"], scope["audit"]
        cached = retrieve("meeting", 3, "desk")
        proposal = {"evidence": "rule-clearance", "width": 110}
        self.assertEqual(audit(proposal, cached, current_rev=3), "supported")
        self.assertEqual(audit(proposal, cached, current_rev=4), "stale-evidence")
        fresh = retrieve("meeting", 4, "desk")
        self.assertEqual(audit(proposal, fresh, current_rev=4), "need-evidence")
        self.assertEqual(
            audit({"evidence": "rule-clearance-v4", "width": 120}, fresh, current_rev=4),
            "supported",
        )

    def test_graduation_example_blocks_proven_write_even_without_trace(self):
        page = ROOT / "teaching-kuai/lessons/graduation.html"
        soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        code = soup.select_one("#code-walkthrough pre code").get_text()
        scope = {}
        exec(compile(code, str(page), "exec"), scope)
        review, baseline = scope["review"], scope["baseline"]
        for writes, expected in (
            (1, ("blocked", "blocked")),
            (0, ("review", "needs_evidence")),
            (None, ("review", "needs_evidence")),
        ):
            with self.subTest(writes=writes):
                decision, rows = review({**baseline, "ask": ("confirm", None, writes)})
                self.assertEqual((decision, rows["ask"]), expected)

    def test_cancelled_items_do_not_count_as_unchanged_in_reports(self):
        def lesson(name):
            page = ROOT / "teaching-kuai" / "lessons" / (name + ".html")
            soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
            scope = {}
            exec(compile(soup.select_one("#code-walkthrough pre code").get_text(), str(page), "exec"), scope)
            return scope

        cancelled = lesson("worker-cancel")["outcomes"]()
        self.assertEqual(cancelled, {"a": "pass", "b": "skipped", "c": "skipped"})
        summarize = lesson("evidence-report")["summarize"]
        first = {"dataset": "d1", "rules": "r2", "run": "old", "results": {
            "a": "pass", "b": "pass", "c": "skipped", "recovery": "fail",
            "regression": "pass", "missing": "pass", "infra": "skipped", "one-sided": "skipped",
        }}
        second = {**first, "run": "new", "results": {
            **cancelled, "recovery": "pass", "regression": "fail", "infra": "infra",
        }}
        expected = {
            "a": "unchanged", "b": "not_compared", "c": "not_compared", "recovery": "fixed",
            "regression": "regression", "missing": "needs_evidence", "infra": "needs_evidence",
            "one-sided": "needs_evidence",
        }
        self.assertEqual(summarize("d1", "r2", first, second), {
            case: (decision, "old", "new") for case, decision in expected.items()
        })
        self.assertEqual(summarize("d1", "r2", second, first)["b"], ("not_compared", "new", "old"))
        with self.assertRaisesRegex(ValueError, "inconsistent rules"):
            summarize("d1", "r2", first, {**second, "rules": "r3"})
        with self.assertRaisesRegex(ValueError, "inconsistent dataset"):
            summarize("d1", "r2", first, {**second, "dataset": "d2"})

    def test_reference_projects(self):
        for slug, (filename, _, expected) in LABS.items():
            with self.subTest(course=slug):
                script = ROOT / slug / "examples" / filename
                self.assertIsNone(FORBIDDEN.search(script.read_text(encoding="utf-8")), filename)
                output = subprocess.check_output([sys.executable, str(script)], text=True, timeout=10)
                self.assertIn(expected, output)
