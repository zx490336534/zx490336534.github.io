"""Article search must describe what its index actually covers."""
from pathlib import Path
import unittest

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]


class BlogSearchLabelTest(unittest.TestCase):
    def test_shared_search_name_and_hint(self):
        for path in ("index.html", "about/index.html", "lab/index.html", "article/agent-ui-testing.html"):
            with self.subTest(page=path):
                html = BeautifulSoup((ROOT / path).read_bytes(), "html.parser")
                label = html.select_one('label[for="article-search"]')
                box = html.select_one('input#article-search[type="search"]')
                self.assertEqual(label.get_text(strip=True), "搜索标题、分类、标签或小节")
                self.assertEqual(box.get("placeholder"), "搜标题、分类、标签或小节…")
