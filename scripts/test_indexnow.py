import unittest

from submit_indexnow import SITE, changed_urls


class IndexNowTest(unittest.TestCase):
    def test_only_canonical_changed_paths_once(self):
        self.assertEqual(changed_urls(["/yijianqing/"] * 2), [SITE + "/yijianqing/"])
        for path in ("//example.org/", "/about/?preview=1", "/missing", "https://example.org/"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                changed_urls([path])
