import ast
import unittest

from bs4 import BeautifulSoup

from blog_code import NBSP, repair_python_spaces


class PythonExamplesTest(unittest.TestCase):
    def test_rich_text_preserves_literals_comments_and_highlighting(self):
        markup = (
            '<pre><code><span>def</span>~example():<br>'
            '~~~~value~=~"""first~line<br>second~line"""<br>'
            '~~~~return~value~~# keep~this</code></pre>'
        ).replace("~", NBSP)
        pre = BeautifulSoup(markup, "lxml").pre
        repair_python_spaces(pre)
        self.assertEqual(pre.span.string, "def")
        once = str(pre)
        repair_python_spaces(pre)
        self.assertEqual(str(pre), once)
        for br in pre.find_all("br"):
            br.replace_with("\n")
        source = pre.get_text()
        ast.parse(source)
        self.assertIn(f'"""first{NBSP}line\nsecond{NBSP}line"""', source)
        self.assertIn(f"# keep{NBSP}this", source)

    def test_numbered_and_highlighted_lines(self):
        for markup in (
            '<pre><span class="line">def~f():</span><span class="line">~~pass</span></pre>',
            '<pre><ol class="linenums"><li>def~f():</li><li><span class="linenum">2</span>~~pass</li></ol></pre>',
        ):
            with self.subTest(markup=markup):
                pre = BeautifulSoup(markup.replace("~", NBSP), "lxml").pre
                repair_python_spaces(pre)
                self.assertNotIn(NBSP, pre.get_text())

    def test_other_languages_and_prose_are_unchanged(self):
        for markup in ('<pre><code class="language-js">if~true: pass</code></pre>',
                       '<pre>plain~text</pre>'):
            pre = BeautifulSoup(markup.replace("~", NBSP), "lxml").pre
            original = str(pre)
            repair_python_spaces(pre)
            self.assertEqual(str(pre), original)


class PublishedExamplesTest(unittest.TestCase):
    @staticmethod
    def block(slug, anchor):
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "article" / (slug + ".html")
        page = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml")
        return page.select_one(f"#{anchor}")

    def test_historical_selenium_search_helper_copies_as_python(self):
        block = self.block("wechat-6f37e7e7fa04c4", "passage-9197a9183bf3")
        for br in block.select("br"):
            br.replace_with("\n")
        source = block.get_text()
        compile(source, "selenium_search_example.py", "exec")
        self.assertIn('//*[@id="db-nav-book"]/div[1]', source)

    def test_awk_adds_one_failure_per_record(self):
        import subprocess

        block = self.block("16c0776c", "passage-25d279e8c052")
        script = "\n".join(line.get_text() for line in block.select(".line"))
        fixture = ("a b c Lin Pass\na b c Lin Fail\na b c Qiao Fail\n"
                   "a b c Qiao Fail\na b c Qiao Pass\na b c Yan Pass\na b c Ren Fail\n")
        output = subprocess.run(["awk", script], input=fixture, text=True,
                                capture_output=True, check=True).stdout
        lines = [line.split() for line in output.splitlines()]
        self.assertEqual(lines[0], ["Tester", "PassTotal", "FailTotal"])
        self.assertEqual({row[0]: tuple(map(int, row[1:])) for row in lines[1:]},
                         {"Lin": (1, 1), "Qiao": (1, 2), "Yan": (1, 0), "Ren": (0, 1)})
