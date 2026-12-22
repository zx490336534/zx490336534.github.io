import unittest
from io import BytesIO, StringIO
from unittest.mock import patch
from urllib.error import HTTPError

from submit_indexnow import ENDPOINT, SITE, changed_urls, main


class IndexNowTest(unittest.TestCase):
    def test_submit_records_receipt_without_echoing_key(self):
        key = "test-key-123"
        for status in (200, 202, 422):
            with self.subTest(status=status), patch.dict("os.environ", INDEXNOW_KEY=key), \
                    patch("sys.argv", ["submit_indexnow.py", "--submit", "/"]), \
                    patch("sys.stdout", new_callable=StringIO) as out, patch("sys.stderr", new_callable=StringIO) as err:
                verification = BytesIO(key.encode())
                verification.url = f"{SITE}/{key}.txt"
                response = BytesIO(b"" if status == 200 else b"receipt test-key-123")
                response.url, response.status = ENDPOINT, status
                if status == 422:
                    response = HTTPError(ENDPOINT, status, "Invalid key", {}, response)
                with patch("submit_indexnow.urlopen", side_effect=[verification, response]):
                    if status == 422:
                        self.assertRaises(SystemExit, main)
                    else:
                        main()
                output = out.getvalue() + err.getvalue()
                self.assertIn(f"HTTP {status}", output)
                self.assertIn("b''" if status == 200 else "receipt [redacted]", output)
                self.assertNotIn(key, output)

    def test_only_canonical_changed_paths_once(self):
        self.assertEqual(changed_urls(["/yijianqing/"] * 2), [SITE + "/yijianqing/"])
        for path in ("//example.org/", "/about/?preview=1", "/missing", "https://example.org/"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                changed_urls([path])
