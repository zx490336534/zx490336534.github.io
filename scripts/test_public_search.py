import unittest

from build_blog import Post, public_search_text


class PublicSearchTest(unittest.TestCase):
    def test_keeps_useful_headings_and_does_not_copy_body_or_sensitive_headings(self):
        post = Post("/article/example.html", "测试教程", "2026-01-01",
                    "<pre>BODY_ONLY_SENTINEL</pre>", "DESCRIPTION_ONLY_SENTINEL",
                    toc=[("1","断言结果"), ("2","测试数据"), ("3","断言结果"),
                         ("4","Token: SAMPLE"), ("5","https://example.test"),
                         ("6","演示 99999999999"), ("7","使用新旧版本"), ("8","密码：示例")])
        self.assertEqual(public_search_text(post), "断言结果 · 测试数据 · 使用新旧版本")


if __name__ == "__main__":
    unittest.main()
