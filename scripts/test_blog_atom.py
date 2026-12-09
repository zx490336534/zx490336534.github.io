import unittest
from build_blog import atom_entry_html


class AtomEntryLinkTests(unittest.TestCase):
    URL = "https://www.zhongxin.website/article/text-fragment-report-links.html"

    def test_bare_fragments_resolve_to_entry(self):
        line = '<a aria-label="示例 href=留在这里" href="#report-module-b">模块 B</a> <a href = \'#details\'>细节</a>'
        expected = line.replace('"#report-module-b"', f'"{self.URL}#report-module-b"').replace("'#details'", f"'{self.URL}#details'")
        self.assertEqual(atom_entry_html(line, self.URL), expected)

    def test_other_destinations_content_and_targets_are_unchanged(self):
        line = ('<a href="https://example.com/#there">外部</a><a href="/topic/">站内</a>'
                '<a data-href="#example" href="#">空片段</a>'
                '<code>&lt;a href="#literal"&gt;</code><p id="report-module-b">目标</p>'
                '<a href="https://example.com/#:~:text=sample">文本片段</a>')
        self.assertEqual(atom_entry_html(line, self.URL), line)
