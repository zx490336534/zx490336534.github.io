"""Notify IndexNow of changed pages. Dry run unless --submit is passed.

Publish the UTF-8 file /<key>.txt containing only your IndexNow key first.
Set INDEXNOW_KEY locally. Example: python3 scripts/submit_indexnow.py / /yijianqing/ --submit
Only a receipt is reported. See https://www.indexnow.org/documentation
"""

import argparse
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

SITE = "https://www.zhongxin.website"
ENDPOINT = "https://api.indexnow.org/indexnow"


def changed_urls(paths):
    sitemap = ET.parse(Path(__file__).resolve().parents[1] / "sitemap.xml")
    allowed = {node.text for node in sitemap.findall("{*}url/{*}loc")}
    urls = list(dict.fromkeys(SITE + path for path in paths))
    if not 1 <= len(urls) <= 10_000 or any(not url.startswith(SITE + "/") or url not in allowed for url in urls):
        raise ValueError("只接受 sitemap.xml 内的站内路径，每次 1 至 10000 条")
    return urls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="本次变更路径，如 /yijianqing/")
    parser.add_argument("--submit", action="store_true", help="核验线上密钥文件后正式提交")
    args = parser.parse_args()
    try:
        urls = changed_urls(args.paths)
    except ValueError as error:
        parser.error(str(error))
    if not args.submit:
        print("仅预览，未提交", *urls, sep="\n")
        return
    key = os.getenv("INDEXNOW_KEY", "")
    if not re.fullmatch("[a-zA-Z0-9-]{8,128}", key):
        parser.error("请配置有效的 INDEXNOW_KEY")
    location = f"{SITE}/{key}.txt"
    try:
        with urlopen(location, timeout=10) as response:
            if response.url != location or response.read(512).strip() != key.encode():
                parser.error("线上密钥文件不匹配，已取消提交")
        data = {"host": urlsplit(SITE).hostname, "key": key, "keyLocation": location, "urlList": urls}
        req = Request(ENDPOINT, json.dumps(data).encode(),
                      {"Content-Type": "application/json; charset=utf-8"})
        with urlopen(req, timeout=20) as response:
            if response.url != req.full_url or response.status not in (200, 202):
                parser.error("未收到有效提交回执")
            print(f"IndexNow 收到 {len(urls)} 条通知，HTTP {response.status}。收录状态需另行核实。")
            print("IndexNow 响应正文", response.read().replace(key.encode(), b"[redacted]"))
    except HTTPError as exc:
        if exc.url == ENDPOINT:
            print("IndexNow 响应正文", exc.read().replace(key.encode(), b"[redacted]"))
        parser.error(f"密钥验证或提交失败，HTTP {exc.code}")
    except OSError:
        parser.error("密钥验证或提交时网络异常，请核对连接")


if __name__ == "__main__":
    main()
