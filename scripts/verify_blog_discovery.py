# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4==4.15.0", "lxml==6.1.3", "nh3==0.3.8"]
# ///
"""Verify the generated discovery contract and optionally compare protected content."""
import argparse
from hashlib import sha256
from collections import Counter, defaultdict
from datetime import date, datetime
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import blog_yijianqing as product
from blog_discovery import (
    AUTHOR_ALIASES, AUTHOR_NAME, AUTHOR_PATH, HOME_TITLE, EDITORIAL_LASTMOD, EVIDENCE, SERIES_PATH,
    SITEMAP_INDEX_PATH, SITEMAP_PATH, VIDEO_SITEMAP_PATH, WATCH, caption_cues, watch_path,
)
from blog_geo import FAQ_DATE, FAQS, GUIDE_DATE, GUIDES, NOTES, STALE_CLAIM, HARD_RISK, SENSITIVE_LINE, SENSITIVE_TOPIC, compact, fragments, safe
from blog_portfolio import dimensions
from build_blog import REDIRECTS
from build_public_courses import COURSE_REDIRECTS, public_course_paths

SITE = "https://www.zhongxin.website"
ROOT = Path(__file__).resolve().parents[1]
STANDALONE = {
    ep["slug"]: ep
    for item in json.loads((ROOT / "scripts/standalone_videos.json").read_text())["series"]
    for ep in item["episodes"]
}
NS = {"map": "http://www.sitemaps.org/schemas/sitemap/0.9", "video": "http://www.google.com/schemas/sitemap-video/1.1"}


def target(path):
    f = ROOT / unquote(path).lstrip("/")
    return f / "index.html" if path.endswith("/") else f


def page(p):
    return BeautifulSoup(target(p).read_text(), "lxml")


def old_page(commit, p):
    rel = target(p).relative_to(ROOT)
    raw = subprocess.check_output(["git", "show", f"{commit}:{rel}"], cwd=ROOT)
    return BeautifulSoup(raw, "lxml")


def verify_calendar_archive(calendar):
    for year, months in calendar.items():
        year_url = f"/archives/{year}/"
        year_page = page(year_url)
        links = year_page.select('nav[aria-label="按月份浏览"] a')
        expected_links = [(f"{year_url}{month}/", f"{len(months[month])} 篇") for month in sorted(months, reverse=True)]
        assert [(link["href"], link.small.get_text(strip=True)) for link in links] == expected_links, year_url
        year_articles = []
        for month in sorted(months, reverse=True):
            month_url = f"{year_url}{month}/"
            month_page = page(month_url)
            expected = [path for _, path in sorted(months[month], reverse=True)]
            assert [a["href"] for a in month_page.select(".post-list .row-title")] == expected, month_url
            assert month_page.select_one(f'main a[href="{year_url}"]'), month_url
            year_articles.extend(expected)
        assert [a["href"] for a in year_page.select(".post-list .row-title")] == year_articles, year_url


def verify_legacy_tag_pages():
    for file in (ROOT / "tags").glob("*/page/*/index.html"):
        parent = file.parents[2]
        index = BeautifulSoup((parent / "index.html").read_text(), "lxml")
        archived = BeautifulSoup(file.read_text(), "lxml")
        back = archived.select_one("main .listing > p a")
        assert back and target(back["href"]) == parent / "index.html", file
        tag = index.h1.get_text(strip=True)
        count = len(index.select(".post-list .row-title"))
        assert back.get_text(strip=True) == f"查看「{tag}」标签当前收录的 {count} 篇文章", file


def verify_product(llms, full):
    doc = page(product.PATH)
    assert product.GUIDE in doc.get_text() and doc.select_one(f'a[href="{product.ARTICLE}"]')
    assert sha256(target(product.CODE).read_bytes()).hexdigest() == "8a48982653c3c00aa762ee0d73b981f06c8b693767ccc0f9e2cf872e49321a03"
    for path in ("/", "/about/", product.PATH):
        markup = page(path)
        image = markup.select_one(f'img.qing-code[src="{product.CODE}"][alt]')
        assert image and image["width"] == image["height"] == "430", path
        if path != product.PATH:
            assert image["loading"] == "lazy" and markup.select_one(f'.qing-card a[href="{product.PATH}"]'), path
        else:
            assert image["fetchpriority"] == "high"
    graph, faq = [json.loads(script.string) for script in doc.select('script[type="application/ld+json"]')]
    app = graph["@graph"][0]
    assert app["@type"] == "SoftwareApplication" and app["operatingSystem"] == "WeChat Mini Program"
    assert app["author"]["@id"] == SITE + AUTHOR_PATH + "#tingbai"
    assert faq["@type"] == "FAQPage" and len(product.QUESTIONS) >= 5
    visible = [(n.summary.get_text(strip=True), n.p.get_text(strip=True)) for n in doc.select(".article-faq details")]
    assert visible == list(product.QUESTIONS) == [(q["name"], q["acceptedAnswer"]["text"]) for q in faq["mainEntity"]]
    assert all(q in full and a in full for q, a in visible)
    assert SITE + "/llms-full.txt" in llms and SITE + product.PATH in llms and SITE + product.PATH in full
    for path in ("/tools/test-cases/", "/tools/agent-eval-lab/", "/tools/spec-collab/"):
        app = json.loads(page(path).select_one('script[type="application/ld+json"]').string)["@graph"][0]
        assert app["@type"] == "WebApplication" and app["author"]["@id"] == SITE + AUTHOR_PATH + "#tingbai", path
        assert SITE + path in llms and SITE + path in full
    feed = ET.parse(target("/atom.xml"))
    entries = {e.findtext("{*}id"): e for e in feed.findall("{*}entry")}
    for slug, source, published, count in (
        ("ai-coding-thinking", "iTlNEAdVZrZcWPZJqMPG7g", "2026-12-22T07:06:12+08:00", 7),
        ("yijianqing-furniture-layout", "_2Tu77ZdiHW0-o0eCLYBhg", "2026-12-21T17:41:51+08:00", 10),
        ("bookkeeping-agent-evaluation", "kE5KXuO5bd3YfTYuQckhdA", "2026-12-16T11:52:10+08:00", 12),
    ):
        path = f"/article/{slug}.html"
        article = page(path)
        assert article.select_one(".source-link")["href"] == "https://mp.weixin.qq.com/s/" + source
        assert article.select_one("time[itemprop=datePublished]")["datetime"] == published
        if published >= list(entries.values())[-1].findtext("{*}published"):
            assert entries[SITE + path].findtext("{*}published") == published
        imgs = article.select(".post-body img[loading=lazy][width][height][alt]")
        assert len(imgs) == count and all(target(img["src"]).is_file() for img in imgs)
    assert page(product.ARTICLE).select_one(f'.read-next a[href="{product.PATH}"]')
    assert page("/article/ai-coding-thinking.html").select_one('#picture-edition a[href="https://mp.weixin.qq.com/s/sf-zaWYpylliRNxQuTw4Cw"]')
    print(f"OK: 一间晴, source links, Atom, llms indexes, {len(FAQS)} FAQ articles and {len(visible)} product questions.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", help="Git revision used to verify article body and video preservation")
    args = parser.parse_args()
    root = ET.parse(target(SITEMAP_INDEX_PATH)).getroot()
    assert root.tag == f'{{{NS["map"]}}}sitemapindex'
    assert [node.text for node in root.findall("map:sitemap/map:loc", NS)] == [
        SITE + SITEMAP_PATH, SITE + VIDEO_SITEMAP_PATH]
    sitemap = ET.parse(target(SITEMAP_PATH))
    videos = ET.parse(target(VIDEO_SITEMAP_PATH))
    web_urls = sitemap.findall("map:url", NS)
    video_urls = videos.findall("map:url", NS)
    sitemap_tag = f"{{{NS['map']}}}"
    seen_dates = {}
    for entry in web_urls:
        loc = entry.findtext("map:loc", namespaces=NS)
        assert loc and entry[0].tag == sitemap_tag + "loc"
        path = urlsplit(loc).path
        assert [child.tag for child in entry] == [sitemap_tag + "loc", sitemap_tag + "lastmod"], path
        observed = entry.findtext("map:lastmod", namespaces=NS)
        assert date.fromisoformat(observed).isoformat() == observed <= date.today().isoformat(), path
        seen_dates[path] = observed
    assert EDITORIAL_LASTMOD.items() <= seen_dates.items()
    for entry in video_urls:
        path = urlsplit(entry.findtext("map:loc", namespaces=NS)).path
        modified = entry.findtext("map:lastmod", namespaces=NS)
        assert modified == seen_dates[path] and modified >= entry.findtext("video:video/video:publication_date", namespaces=NS)[:10], path
    assert [n.text for n in root.findall("map:sitemap/map:lastmod", NS)] == [
        max(seen_dates.values()), max(n.findtext("map:lastmod", namespaces=NS) for n in video_urls)]
    assert len(video_urls) == len(WATCH) + len(STANDALONE)
    assert {entry.findtext("map:loc", namespaces=NS) for entry in video_urls} == {
        SITE + watch_path(slug) for slug in list(WATCH) + list(STANDALONE)
    }
    paths = [urlsplit(loc.text).path for loc in sitemap.findall("map:url/map:loc", NS)]
    assert len(paths) == len(set(paths))
    assert {product.PATH, "/llms.txt", "/llms-full.txt"} <= set(paths)
    assert {path for path in paths if path.startswith("/teaching-")} == public_course_paths()
    playlist_paths = {link["href"] for link in page("/videos/").select(".vc-card > a")}
    assert playlist_paths and {path for path in paths if path.startswith("/videos/series/")} == playlist_paths
    for path in (p for p in paths if p.startswith("/series/") and p != "/series/"):
        expected = "/videos" + path
        links = page(path).select('.series-start-links a[href^="/videos/"]')
        assert [link["href"] for link in links] == ([expected] if expected in playlist_paths else []), path
    case_watch = page(SERIES_PATH).select('.editorial-evidence a[href^="/videos/watch/"]')
    case_watch_slugs = ("promptfoo-agent-regression", "kitaru-agent-replay-regression",
                        "llm-judge-empty-output", "agent-ui-testing", "temporal-agent-recovery")
    assert set(case_watch_slugs) <= WATCH.keys()
    assert [link["href"] for link in case_watch] == [watch_path(slug) for slug in case_watch_slugs]
    assert all(page(link["href"]).select_one("main video") for link in case_watch)
    eli5 = page("/article/wechat-d41d5dcfd90fdd.html")
    eli5_guide = eli5.select_one("main section.reading-guide[data-reading-kind=editorial]")
    assert eli5_guide and eli5_guide.h2.get_text(strip=True) == "ELI5 是什么？"
    assert "Explain Like I’m Five" in eli5_guide.get_text(" ", strip=True)
    assert len({a["href"] for a in eli5_guide.select('a[href*="/eli5-"]')}) == 5
    assert not set(COURSE_REDIRECTS).intersection(paths)
    assert (ROOT / "favicon.ico").read_bytes().startswith(b"\x00\x00\x01\x00")
    for old, new in COURSE_REDIRECTS.items():
        redirect = page(old)
        assert redirect.select_one('meta[http-equiv="refresh"]')["content"] == f"0; url={new}"
        assert redirect.select_one("main a")["href"] == new
    assert all(loc.text == SITE + p for loc, p in zip(sitemap.findall("map:url/map:loc", NS), paths))
    robots = (ROOT / "robots.txt").read_text()
    assert {line for line in robots.splitlines() if line.startswith("Sitemap:")} == {
        f"Sitemap: {SITE}{SITEMAP_INDEX_PATH}", f"Sitemap: {SITE}{SITEMAP_PATH}", f"Sitemap: {SITE}{VIDEO_SITEMAP_PATH}"
    }
    assert "Disallow: /" not in robots
    articles = list((ROOT / "article").glob("*.html"))
    assert set("/article/" + article.name for article in articles) <= set(paths)
    for path in paths:
        assert target(path).is_file(), path
        if path in {"/llms.txt", "/llms-full.txt"}:
            continue
        markup = page(path)
        canonicals = markup.select('link[rel=canonical]')
        assert len(canonicals) == 1 and canonicals[0]["href"] == SITE + path, path
        assert not markup.select_one('meta[name="robots"][content*="noindex"]'), path
        assert len(markup.select("h1")) == 1, path
        assert len(markup.select('meta[name="description"][content]')) == 1, path
        assert markup.select_one('meta[name="description"]')["content"].strip(), path
        assert len(markup.select('meta[property="og:type"]')) == 1, path
        assert [tag["content"] for tag in markup.select('meta[property="og:url"]')] == [SITE + path], path
        pictures = [tag["content"] for tag in markup.select('meta[property="og:image"]')]
        assert len(pictures) == 1 and pictures[0].startswith(SITE + "/"), path
        assert target(urlsplit(pictures[0]).path).is_file(), path
        assert [tag["content"] for tag in markup.select('meta[name="twitter:image"]')] == pictures, path
        data = json.loads(markup.select_one('script[type="application/ld+json"]').string)
        assert data.get("@graph", [data])[0]["url"] == SITE + path, path
        if path in playlist_paths:
            queue = markup.select_one('main section.vp-queue[aria-labelledby="vp-episodes"]')
            assert queue and queue.select_one('h2#vp-episodes') and queue.select('a[data-player-episode]'), path

    harness = "/article/wechat-8c84f5ed0590a0.html"
    spec_demo = "/tools/spec-collab/"
    harness_lead = page(harness).select_one('.reading-guide[data-reading-kind="editorial"]')
    assert len(harness_lead.select('nav a[href^="#"]')) == 3
    assert harness_lead.select_one(f'a[href="{spec_demo}"]')
    assert page(spec_demo).select_one(f'header nav a[href="{harness}"]')
    eval_lab = "/tools/agent-eval-lab/"
    assert page(SERIES_PATH).select_one(f'section[aria-labelledby="case-reads"] a[href="{eval_lab}"]')
    for address in ("/", "/lab/"):
        assert page(address).select_one(f'.resource-card[href="{eval_lab}"]'), address
    assert page(eval_lab).select_one(f'a[href="{SITE}/lab/"]') and page(eval_lab).select_one(f'a[href="{SITE}/series/agent-development/"]')

    published_categories = {}
    catalog = json.loads((ROOT / "scripts/topic_catalog.json").read_text())
    members = defaultdict(set)
    for slug, (key, *_) in catalog["posts"].items():
        path = f"/article/{slug}.html"
        if path not in paths:
            continue
        parts = key.split("/")
        for i in range(len(parts)):
            members["/".join(parts[:i + 1])].add(path)
    for key, (label, description) in catalog["topics"].items():
        category = f"/categories/{key}/"
        document = page(category)
        assert document.h1.get_text(strip=True) == label, category
        assert document.select_one('meta[name="description"]')["content"] == description, category
        collection = json.loads(document.select_one('script[type="application/ld+json"]').string)["@graph"][0]
        assert (collection["@type"], collection["url"], collection["description"]) == ("CollectionPage", SITE + category, description), category
        if category in paths:
            group = frozenset(members[key])
            assert len(group) >= 4 and group not in published_categories, category
            assert not document.select_one('meta[name="robots"][content*="noindex"]'), category
            assert {link["href"] for link in document.select(".catalog-results .row-title")} == group, category
            published_categories[group] = category
    assert set(published_categories) == {frozenset(group) for group in members.values() if len(group) >= 4}
    assert {p for p in paths if p.startswith("/categories/")} == {"/categories/", *published_categories.values()}
    guide_counts = Counter()
    recommendations = {}
    calendar = defaultdict(lambda: defaultdict(list))
    assert not (GUIDES.keys() & (NOTES.keys() | EVIDENCE.keys()))
    assert (GUIDES.keys() | NOTES.keys() | EVIDENCE.keys()) <= {article.stem for article in articles}
    assert not (NOTES.keys() & EVIDENCE.keys())
    assert len(FAQS) >= 50 and FAQS.keys() <= (GUIDES.keys() | NOTES.keys() | EVIDENCE.keys())
    assert {"agents-md-to-lint-and-tests", "ai-coding-thinking", "bookkeeping-agent-evaluation", "yijianqing-furniture-layout"} <= FAQS.keys() & GUIDES.keys()
    full = target("/llms-full.txt").read_text()
    seen_titles, seen_summaries, seen_questions, seen_answers = set(), set(), set(), set()
    for article in articles:
        path = "/article/" + article.name
        markup = page(path)
        published = markup.select_one('time[itemprop~="datePublished"]')["datetime"]
        calendar[published[:4]][published[5:7]].append((published, path))
        data = json.loads(markup.select_one('script[type="application/ld+json"]').string)["@graph"]
        assert len(data) == 2 and data[0]["@type"] in ("BlogPosting", ["BlogPosting", "TechArticle"]), path
        assert data[1]["@type"] == "BreadcrumbList" and data[1]["itemListElement"][-1]["item"] == SITE + path, path
        headline = markup.select_one("h1.post-title").get_text(strip=True)
        posting = data[0]
        byline = markup.select_one(".post-author")
        author = posting["author"]
        byline_name = byline.get_text(strip=True)
        # Canonical entity is 听白; legacy bylines (zx钟) ride along as
        # alternateName so engines merge them instead of splitting.
        assert posting["headline"] == headline and (
            author["name"] == byline_name
            or (author["name"] == AUTHOR_NAME and byline_name in author.get("alternateName", []))), path
        assert markup.title.string == markup.select_one('meta[property="og:title"]')["content"] == markup.select_one('meta[name="twitter:title"]')["content"], path
        assert posting["description"] == markup.select_one('meta[property="og:description"]')["content"] == markup.select_one('meta[name="twitter:description"]')["content"], path
        assert posting["description"] == markup.select_one('meta[name="description"]')["content"], path
        assert "http://" not in posting["description"] and "https://" not in posting["description"], path
        assert posting["description"] != headline, path
        assert posting["datePublished"] == published and posting["dateModified"][:10] == seen_dates[path] >= published[:10], path
        assert posting["publisher"]["@id"] == SITE + AUTHOR_PATH + "#tingbai" and posting["inLanguage"] == "zh-CN", path
        assert posting["mainEntityOfPage"]["@id"] == SITE + path and posting["image"] and posting["keywords"], path
        assert markup.select_one(".article-cover img[fetchpriority=high][width][height]"), path
        assert posting["isPartOf"]["@id"] == SITE + "/#website", path
        if byline_name in (AUTHOR_NAME, *AUTHOR_ALIASES):
            assert author["url"] == SITE + AUTHOR_PATH and author["@id"] == SITE + AUTHOR_PATH + "#tingbai", path
            assert byline.select_one('a[rel="author"]')["href"] == AUTHOR_PATH, path
        elif byline_name == "测试游记":
            assert author["@type"] == "Organization" and author["url"] == SITE + "/", path
        else:
            assert author["@type"] == "Person", path
            assert "@id" not in author and "url" not in author and not byline.a, path
        if "image" in posting:
            assert markup.select_one('meta[name="robots"]')["content"] == "max-image-preview:large", path
            assert target(urlsplit(posting["image"]).path).is_file(), path
        assert data[0].get("articleSection") == [a.get_text(strip=True) for a in markup.select(".article-path a")][1:], path
        card = markup.select_one(".article-main > .editorial-evidence")
        assert bool(card) == (article.stem in EVIDENCE), path
        if card:
            assert card.name == "section" and len(card.select("dd")) == 3, path
            assert not markup.select_one(".post-body .editorial-evidence"), path
        guide = markup.select_one(".article-main > .reading-guide")
        assert bool(guide) != bool(card), path
        guide_counts[guide["data-reading-kind"] if guide else "original-editorial"] += 1
        original_body = markup.select_one(".post-body")
        assert markup.select_one('meta[name="author"]')["content"] == byline_name, path
        assert markup.select_one('meta[property="article:published_time"]')["content"] == published, path
        assert posting.get("keywords", []) == [a.get_text(strip=True) for a in markup.select(".post-tags a")], path
        if markup.select_one(".series-progress"):
            assert "篇｜" not in headline and "篇｜" not in markup.title.string, path
        for seen, text in [(seen_titles, markup.title.string), (seen_summaries, posting["description"])]:
            assert text and text not in seen, path
            seen.add(text)
        review = GUIDES.get(article.stem) or NOTES.get(article.stem) or EVIDENCE.get(article.stem)
        if review:
            question, answer = review[:2]
            panel = card or guide
            assert panel.h2.get_text(strip=True) == question and question.endswith("？"), path
            assert answer == posting["abstract"] and answer in panel.get_text(" ", strip=True), path
            assert question not in seen_questions and answer not in seen_answers, path
            seen_questions.add(question)
            seen_answers.add(answer)
        faq_section = markup.select_one(".article-main > .article-faq")
        faq_scripts = [json.loads(tag.string) for tag in markup.select('script[type="application/ld+json"]')[1:]]
        if article.stem in FAQS:
            assert question in full and answer in full and f"]({SITE}{path})" in full, path
            assert faq_section and faq_section.h2.get_text(strip=True) == "常见问题", path
            assert len(faq_scripts) == 1 and faq_scripts[0]["@type"] == "FAQPage", path
            visible = [(item.summary.get_text(strip=True), item.p.get_text(strip=True))
                       for item in faq_section.select(".faq-item")]
            structured = [(entry["name"], entry["acceptedAnswer"]["text"])
                          for entry in faq_scripts[0]["mainEntity"]]
            assert visible == structured == [tuple(pair) for pair in FAQS[article.stem]], path
            assert faq_section.find_next_sibling() == markup.select_one(".article-comments"), path
        else:
            assert not faq_section and not faq_scripts, path
        if article.stem in GUIDES:
            anchor = review[2]
            reference = guide.select_one(".reading-scope a")
            assert unquote(reference["href"]) == "#" + anchor, path
            assert guide.time["datetime"] == (FAQ_DATE if article.stem in FAQS else GUIDE_DATE), path
            if article.stem in FAQS:
                assert len(answer) >= 20 and not any(pattern.search(question + answer) for pattern in (STALE_CLAIM, HARD_RISK, SENSITIVE_LINE)), path
            if anchor != "article-text":
                source = original_body.find(id=anchor)
                assert source and compact(source.get_text(" ", strip=True)) == reference.get_text(strip=True), path
                assert not SENSITIVE_LINE.search(anchor) and not HARD_RISK.search(anchor), path
        if card:
            links = card.select('dd a[href^="#"]')
            for link, anchor in zip(links, EVIDENCE[article.stem][4], strict=True):
                heading = original_body.find(id=anchor)
                assert heading and unquote(link["href"][1:]) == anchor, (path, anchor)
                assert compact(heading.get_text(" ", strip=True)) == link.get_text(strip=True), (path, anchor)
        next_reads = markup.select_one(".article-main > .read-next")
        if next_reads:
            assert not SENSITIVE_TOPIC.search(headline) and not SENSITIVE_LINE.search(headline), path
            assert not HARD_RISK.search(original_body.get_text(" ", strip=True)), path
            assert next_reads.select_one(".read-next-topic")["href"] == markup.select(".article-path a")[-1]["href"], path
            links = [a["href"] for a in next_reads.select("li a")]
            assert len(links) <= 3 and len(links) == len(set(links)) and path not in links, path
            assert set(links).isdisjoint(a["href"] for a in markup.select(".article-main .related a")), path
            recommendations[path] = links
        elif guide and guide["data-reading-kind"] == "restricted":
            assert not markup.select_one(".read-next"), path
        for demo in original_body.select("video.inline-demo"):
            clip, poster = target(demo["src"]), target(demo["poster"])
            assert clip.suffix == ".mp4" and poster == clip.with_suffix(".webp"), path
            assert clip.is_file() and poster.is_file(), (path, clip, poster)
            assert demo.has_attr("controls") and demo["preload"] == "none" and not demo.has_attr("autoplay"), path
        if guide:
            assert guide.find_next_sibling() == original_body and guide.select_one("h2"), path
            assert not guide.select("script, code, pre, img, iframe"), path
            kind = guide["data-reading-kind"]
            assert guide.name == ("section" if kind == "editorial" or article.stem in GUIDES else "aside"), path
            for entry in guide.select('a[href^="#"]'):
                fragment = unquote(entry["href"][1:])
                assert fragment == "article-text" or original_body.find(id=fragment), (path, fragment)
            for entry in guide.select('nav a[href]'):
                fragment = unquote(entry["href"][1:])
                assert compact(original_body.find(id=fragment).get_text(" ", strip=True)) == entry.get_text(strip=True), path
                if kind != "editorial":
                    assert not SENSITIVE_LINE.search(fragment) and not HARD_RISK.search(fragment), path
                    assert safe(entry.get_text(strip=True), 3, 58, min_han=2), path
            if kind == "excerpt":
                quote = guide.select_one("blockquote")
                attribution = quote.select_one("cite")
                key = unquote(attribution.a["href"][1:])
                text = compact(" ".join(part for part in quote.find_all(string=True, recursive=False)))
                assert safe(text, 30, 112) and not HARD_RISK.search(text), path
                assert any(key == anchor and any(text in p for p in paragraphs)
                           for anchor, _, _, paragraphs in fragments(original_body)), path
            if kind == "restricted":
                assert not guide.select("blockquote, nav") and [a["href"] for a in guide.select("a")] == ["#article-text"], path
        track = markup.select_one(".article-video video track")
        transcripts = markup.select(".article-video > details.video-transcript")
        assert len(transcripts) == int(track is not None), path
        if track:
            assert transcripts[0].summary and not transcripts[0].has_attr("open"), path
            assert [p.get_text() for p in transcripts[0].select("p")] == [
                text for _, text in caption_cues(target(track["src"]))
            ], path
        if args.baseline:
            previous = old_page(args.baseline, path)
            old_body = previous.select_one(".post-body")
            # Compare the original rendering with only the documented H1 scope correction.
            for heading in old_body.find_all("h1"):
                heading.name = "h2"
            assert old_body.decode_contents() == original_body.decode_contents(), path
            for panel in [*previous.select(".article-video > .video-transcript"), *transcripts]:
                panel.decompose()
            # A migrated recording keeps its original download URL on its watch page.
            old_video, new_video = previous.select_one(".article-video"), markup.select_one(".article-video")
            if old_video and new_video and old_video.source["src"] != new_video.source["src"]:
                old_src = old_video.source["src"]
                assert page(watch_path(article.stem)).select_one(f'a[href="{old_src}"]'), path
                assert new_video.source["src"] == "/videos/article-media/" + Path(old_src).name, path
                old_video.source["src"] = new_video.source["src"]
                old_video.select_one(".article-video-download a")["href"] = new_video.source["src"]
            assert str(old_video) == str(new_video), path
            # Responsive variants may add size hints, while the original cover must stay identical.
            old_cover = previous.select_one(".article-cover img")
            if old_cover and not old_cover.has_attr("width"):
                cover = markup.select_one(".article-cover img")
                if size := dimensions(cover["src"], ROOT):
                    assert (int(cover["width"]), int(cover["height"])) == size, path
                    for attribute in ("width", "height", "srcset", "sizes"):
                        if attribute not in old_cover.attrs:
                            cover.attrs.pop(attribute, None)
            for selector in (".article-cover", "a.source-link", 'meta[property="og:image"]'):
                assert str(previous.select_one(selector)) == str(markup.select_one(selector)), (path, selector)

    for source, readings in recommendations.items():
        assert all(target in recommendations for target in readings), source
    assert "/article/kitaru-agent-replay-regression.html" in recommendations["/article/promptfoo-agent-regression.html"]
    assert "/article/temporal-agent-recovery.html" in recommendations["/article/agent-ui-testing.html"]
    print(f"OK: {len(published_categories)} distinct category landing pages; {len(recommendations)} next-read sections, {sum(map(len, recommendations.values()))} topical links.")
    manifest = json.loads((ROOT / "scripts" / "article_videos.json").read_text())
    for slug in WATCH:
        markup = page(watch_path(slug))
        source_url = markup.select_one("video source")["src"]
        absolute_source = SITE + source_url if source_url.startswith("/") else source_url
        cap = markup.select_one("video track")["src"]
        data = json.loads(markup.select_one('script[type="application/ld+json"]').string)["@graph"][0]
        assert datetime.fromisoformat(data["uploadDate"].replace("Z", "+00:00")).tzinfo is not None, slug
        assert data["@type"] == "VideoObject" and data["contentUrl"] == absolute_source
        assert source_url == manifest[f"/article/{slug}.html"]["src"], slug
        assert (source_url == f"/videos/article-media/{slug}-xiaoxiao.mp4" and target(source_url).is_file()) or re.fullmatch(
            rf"https://github\.com/zx490336534/zx490336534\.github\.io/releases/download/article-videos-[a-z0-9-]+/{slug}-xiaoxiao\.mp4",
            source_url), slug
        assert data["mainEntityOfPage"] == SITE + watch_path(slug) and data["@id"] == data["url"] + "#video"
        assert data["isBasedOn"] == SITE + f"/article/{slug}.html"
        assert len(markup.select("main video")) == 1 and markup.select_one("main video#video[controls]")
        assert markup.select_one('meta[property="og:video"]')["content"] == absolute_source
        sitemap_entry = next(entry for entry in video_urls if entry.findtext("map:loc", namespaces=NS) == SITE + watch_path(slug))
        assert sitemap_entry.findtext("video:video/video:publication_date", namespaces=NS) == data["uploadDate"]
        assert sitemap_entry.findtext("video:video/video:content_loc", namespaces=NS) == absolute_source
        cues = [text for _, text in caption_cues(target(cap))]
        assert [p.get_text(strip=True) for p in markup.select(".watch-transcript section p")] == cues, slug
        art = page(f"/article/{slug}.html")
        assert art.select_one(".article-video video source")["src"] == source_url
        assert art.select_one(".article-header .watch-link a")["href"] == watch_path(slug)
        assert data["name"] == markup.h1.get_text(strip=True) == sitemap_entry.findtext("video:video/video:title", namespaces=NS)
        assert data["description"] == sitemap_entry.findtext("video:video/video:description", namespaces=NS)
        entry = manifest[f"/article/{slug}.html"]
        if "release_src" in entry:
            assert markup.select_one(f'a[href="{entry["release_src"]}"]'), slug
        chapters = entry["watch"]["chapters"] if "watch" in entry else WATCH[slug][2]
        assert len(markup.select(".watch-transcript section")) == len(chapters), slug
        assert [(clip["startOffset"], clip["name"]) for clip in data["hasPart"]] == [
            (start, label) for start, label in chapters
        ], slug

    for slug, entry in STANDALONE.items():
        markup = page(watch_path(slug))
        source_url = markup.select_one("video source")["src"]
        absolute_source = SITE + source_url if source_url.startswith("/") else source_url
        cap = markup.select_one("video track")["src"]
        data = json.loads(markup.select_one('script[type="application/ld+json"]').string)["@graph"][0]
        assert datetime.fromisoformat(data["uploadDate"].replace("Z", "+00:00")).tzinfo is not None, slug
        assert data["@type"] == "VideoObject" and data["contentUrl"] == absolute_source
        assert source_url == entry["src"], slug
        assert re.fullmatch(
            rf"https://github\.com/zx490336534/zx490336534\.github\.io/releases/download/article-videos-[a-z0-9-]+/{slug}-xiaoxiao\.mp4",
            source_url), slug
        assert data["mainEntityOfPage"] == SITE + watch_path(slug) and data["@id"] == data["url"] + "#video"
        if entry.get("article"):
            assert data["isBasedOn"] == SITE + entry["article"], slug
            assert markup.select_one(f'.watch-resources a[href="{entry["article"]}"]'), slug
        else:
            assert "isBasedOn" not in data, slug
        assert len(markup.select("main video")) == 1 and markup.select_one("main video#video[controls]")
        assert markup.select_one('meta[property="og:video"]')["content"] == absolute_source
        assert data["width"] == entry["width"] and data["height"] == entry["height"], slug
        sitemap_entry = next(entry2 for entry2 in video_urls if entry2.findtext("map:loc", namespaces=NS) == SITE + watch_path(slug))
        assert sitemap_entry.findtext("video:video/video:publication_date", namespaces=NS) == data["uploadDate"]
        assert sitemap_entry.findtext("video:video/video:content_loc", namespaces=NS) == absolute_source
        cues = [text for _, text in caption_cues(target(cap))]
        assert [p.get_text(strip=True) for p in markup.select(".watch-transcript section p")] == cues, slug
        assert data["name"] == markup.h1.get_text(strip=True) == sitemap_entry.findtext("video:video/video:title", namespaces=NS)
        assert data["description"] == sitemap_entry.findtext("video:video/video:description", namespaces=NS)
        assert len(markup.select(".watch-transcript section")) == len(entry["chapters"]), slug
        assert [(clip["startOffset"], clip["name"]) for clip in data["hasPart"]] == [
            (start, label) for start, label in entry["chapters"]
        ], slug

    from blog_portfolio import PROFILE_SHARE_ALT, PROFILE_SHARE_IMAGE
    forbidden = re.compile(r"面试官|简历|履历|直招|求职|应聘|寻找工作机会")
    for pattern in ("*.html", "*.vtt", "*.xml", "llms*.txt", "search.json"):
        for file in ROOT.rglob(pattern):
            if file.is_file() and "node_modules" not in file.parts:
                match = forbidden.search(file.read_text())
                assert not match, (file, match.group())
    home = page("/")
    assert home.select_one('meta[property="og:image"]')["content"] == SITE + PROFILE_SHARE_IMAGE
    assert len(home.select("h1")) == 1 and home.title.string == HOME_TITLE and "Agent 评测" in HOME_TITLE
    assert home.select_one(f'main a[href="{SERIES_PATH}#case-reads"]')
    assert home.select_one(f'.publication-intro a[href="{AUTHOR_PATH}"]')
    assert [a["href"] for a in home.select(".publication-intro .profile-links a")] == [
        "#featured-work", eval_lab, "/about/#background"]
    assert home.select_one('.publication-intro a[href="/about/#background"]').text == "关于与联系"
    assert home.select_one(".front-lead") and home.select(".front-gallery img[srcset]")
    assert not home.select_one('[data-popular-list], [data-popular-basis], #popular')
    assert "热门文章" not in home.get_text()
    assert home.select_one("#featured-reading #featured-reading-title").text == "精选阅读"
    for group, slugs in zip(home.select("#featured-reading ul"), (
        ("skill-regression-testing", "promptfoo-agent-regression", "llm-judge-empty-output", "agents-md-to-lint-and-tests"),
        ("agent-ui-testing", "traffic-replay-diff-report", "wechat-aa502c8ddb12db", "wechat-48b4c16be62430"),
    ), strict=True):
        assert set(slugs) <= FAQS.keys()
        assert [a["href"] for a in group.select("a")] == [f"/article/{slug}.html" for slug in slugs]
    assert {"/tags/", "/categories/"} <= {a["href"] for a in home.select(".publication-topics a")}
    assert {"/tags/", "/categories/"} <= {a["href"] for a in page("/archives/").select("main a")}
    for address in ("/", "/about/", "/lab/", "/archives/", "/categories/", "/tags/", "/article/agent-ui-testing.html"):
        doc = page(address)
        assert [(a.text, a["href"]) for a in doc.select(".masthead nav a")] == [
            ("首页", "/"), ("作品集", "/about/"), ("工具与工坊", "/lab/"),
            ("系列", "/series/"), ("视频", "/videos/"), ("归档", "/archives/")], address
        assert {"/tags/", "/categories/"} <= {a["href"] for a in doc.select("footer a")}, address
    for address in ("/", "/about/", "/lab/", "/series/", product.PATH):
        doc = page(address)
        for key, value in (("title", doc.title.string), ("description", doc.select_one('meta[name="description"]')["content"])):
            assert doc.select_one(f'meta[property="og:{key}"]')["content"] == value
            assert doc.select_one(f'meta[name="twitter:{key}"]')["content"] == value
    website = json.loads(home.select_one('script[type="application/ld+json"]').string)["@graph"][0]
    assert website["@type"] == "WebSite" and website["@id"] == SITE + "/#website"
    series = page(SERIES_PATH)
    case_guide = series.select_one('section[aria-labelledby="case-reads"]')
    assert case_guide.find_previous_sibling(class_="series-start")
    assert case_guide.find_next_sibling(class_="series-stage")
    expected_cases = [f"/article/{slug}.html#evidence-title" for slug in EVIDENCE]
    expected_cases.append("/article/bookkeeping-agent-evaluation.html#reading-guide-title")
    case_links = [a["href"] for a in case_guide.select('ul a[href^="/article/"]')]
    assert Counter(case_links) == Counter(expected_cases), case_links
    for href in case_links:
        path, fragment = href.split("#")
        anchors = page(path).find_all(id=fragment)
        assert len(anchors) == 1 and anchors[0].name == "h2", href
    tool = page("/tools/test-cases/")
    tool_guide = tool.select_one("section.tool-guide")
    assert len(tool.select(".tool-guide")) == 1 and tool_guide.h1 and tool_guide.find_next_sibling(id="root")
    assert not tool_guide.h1.find_parent("details") and tool.select_one("#site-analytics")
    assert "兼容的模型网关" in tool_guide.p.get_text(strip=True)
    sample = "/videos/portfolio/ai-test-cases-demo-v5-sample.csv"
    assert tool_guide.select_one(f'a[href="{sample}"]') and "系统仍只有 1 条有效预约" in target(sample).read_text()
    assert len(tool.select('meta[name="description"]')) == 1
    if args.baseline:
        before = old_page(args.baseline, "/tools/test-cases/")
        executable = 'script:not([src]):not([type="application/ld+json"])'
        assert [s.string for s in before.select(executable)] == [s.string for s in tool.select(executable)]
    must_email = "mailto:490336534@qq.com"
    for address in ("/", "/archives/", "/series/agent-development/", "/videos/", "/article/promptfoo-agent-regression.html"):
        footer = page(address).select_one("footer .footer-contact")
        assert [a["href"] for a in footer.select("a[href]")] == [must_email, "https://github.com/zx490336534"], address
    assert page("/about/").select_one(f'.profile-contact a[href="{must_email}"]')
    profile = page("/about/")
    person = json.loads(profile.select_one('script[type="application/ld+json"]').string)["@graph"][0]["mainEntity"]
    assert person["@id"] == website["publisher"]["@id"] == SITE + AUTHOR_PATH + "#tingbai"
    assert person["name"] == AUTHOR_NAME and person["alternateName"] == list(AUTHOR_ALIASES)
    cards = profile.select("#selected-work .work-card")
    assert len(cards) == 4 and len(profile.select("h1")) == 1 and profile.h1.text == "听白的作品集"
    assert profile.select_one(".page-heading p").get_text().strip() == "资深测试开发｜AI 应用质量 · 9 年+质量工程与 AI 应用实战 · 杭州"
    assert profile.select_one(f'#contact a[href="{must_email}"]') and profile.select_one('#contact [data-copy-email][hidden]')
    assert profile.select_one('.work-profile-links a[href="#background"]').text == "背景与技术栈"
    assert profile.select_one("#background #background-title").text == "背景与技术栈"
    assert "优先考虑" not in profile.select_one("#background").text
    assert profile.select_one("#contact p").text == "欢迎技术交流或合作，直接发邮件即可。"
    assert [item.get_text(strip=True) for item in profile.select("#background .timeline li")] == [
        "2022.09–2026.12群核科技", "2021.06–2022.08微医集团", "2018.05–2021.06浙江宇视科技", "2016.11–2018.03浙江远望信科"]
    assert not profile.select_one('a[href^="tel:"], a[href$=".pdf" i]')
    assert not re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", profile.get_text(" ", strip=True))
    for a, anchor in zip(profile.select(".work-profile-links a"), (
            "selected-work", "enterprise-cases", "background", "qa-foundation", "contact"), strict=True):
        assert a["href"] == "#" + anchor and profile.find(id=anchor)
    assert [a["href"] for a in home.select("#featured-work h3 a")] == ["/about/#" + card["id"] for card in cards]
    assert profile.find(id="agent-recovery")
    for card in cards:
        assert [dt.get_text(strip=True) for dt in card.select("dt")] == ["我负责什么", "怎么做", "怎么核对"]
        for a in card.select('a[href^="/"]'):
            link = urlsplit(a["href"])
            assert target(link.path).is_file() and (not link.fragment or page(link.path).find(id=link.fragment)), a["href"]
    assert profile.select_one('.work-card a[href="https://github.com/zx490336534/next-ai-test-cases"]')
    from blog_portfolio import CODEX_EVIDENCE_TEST, CODEX_INSTALL, CODEX_RELEASE, CODEX_SELECTION_TEST
    plugin_card = profile.select_one("#ai-test-cases")
    assert plugin_card.select_one(f'a[href="{CODEX_RELEASE}"]')
    assert plugin_card.select_one(f'a[href="{CODEX_INSTALL}"]').get_text(strip=True) == "看本地安装说明"
    plugin_proof_links = [
        a["href"] for a in plugin_card.select('a[href*="/tests/codex-plugin.test.ts"]')
    ]
    assert plugin_proof_links == [CODEX_SELECTION_TEST, CODEX_EVIDENCE_TEST]
    assert all("/blob/v0.4.0/" in href and "-L" in href for href in plugin_proof_links)
    assert plugin_card.select_one(".work-kind").get_text(strip=True) == "源码公开的应用"
    assert "已选用例都要重新确认" in plugin_card.get_text(" ", strip=True)
    assert "仍可查到当时执行的版本" in plugin_card.get_text(" ", strip=True)
    assert must_email not in profile.select_one('script[type="application/ld+json"]').string
    if args.baseline:
        assert old_page(args.baseline, "/about/").select_one(".post-body").decode_contents() == profile.select_one(".post-body").decode_contents()
    edit = "https://github.com/zx490336534/next-ai-test-cases/blob/main/eval/edit.mts"
    spec = "https://github.com/zx490336534/dsh-spec-collab"
    for doc in (home, profile, page("/lab/"), tool):
        assert doc.select_one(f'a[href="{edit}"]')
    for path in ("eval", "tests"):
        assert plugin_card.select_one(f'a[href="https://github.com/zx490336534/next-ai-test-cases/tree/main/{path}"]')
    for doc in (home, profile, page("/lab/"), page(spec_demo)):
        assert doc.select_one(f'a[href="{spec}"]')
    assert "按原 ID" in plugin_card.text and "越界修改" in plugin_card.text
    from blog_discovery import PRIORITY_EVAL_TEST
    proof = plugin_card.select_one("#priority-edit-evidence")
    assert proof and all(s in proof.text for s in ("拒绝加入", "success=true、collateral=0", "false/1、false/2", "61 个项目单测", "本地构造数据"))
    assert proof.select_one(f'a[href="{PRIORITY_EVAL_TEST}"]')
    assert "只允许 P1 → P0" in home.select_one(".assertion-example").text
    for slug in ("promptfoo-agent-regression", "kitaru-agent-replay-regression", "temporal-agent-recovery"):
        assert profile.select_one(f'#agent-regression a[href="/article/{slug}.html"]')
        assert profile.select_one(f'#agent-regression a[href="{watch_path(slug)}#transcript-title"]')
    for doc in (home, profile):
        cases = doc.select(".enterprise-cases article")
        assert len(cases) == 2 and all(s in cases[0].text for s in ("AIHome", "落盘", "CI", "200 条预发 UI 回归"))
        assert all(s in cases[1].text for s in ("KuAI", "LangGraph", "Langfuse", "共同开发"))
    assert [s.text for s in profile.select(".profile-skills strong")] == [
        "AI 应用质量与 Agent 评测", "测试开发与质量基本功", "AI 应用全栈与工程协作"]
    for repo in ("pytest-mini", "selenium-po"):
        assert profile.select_one(f'#qa-foundation a[href="https://github.com/zx490336534/{repo}"]')
    assert not profile.select_one('a[href*="github.com/zx490336534/UITest" i]')
    assert f"{len(articles)} 篇" in profile.select_one("#qa-foundation").text
    for course in ("kuai", "aihom"):
        path = f"/teaching-{course}/lessons/index.html"
        assert profile.select_one(f'#qa-foundation a[href="{path}"]') and len(page(path).select(".lesson-tile a")) == 24
    assert [len(group.select(".resource-card")) for group in page("/lab/").select(".resource-grid")] == [3, 2]
    for doc in (tool, page(spec_demo), page(eval_lab)):
        assert doc.select_one('nav a[href="/about/"]')
    lab_doc = page(eval_lab)
    for selector in (".sidebar", ".mobile-header"):
        assert {"/", "/about/"} <= {a["href"] for a in lab_doc.select(selector + " a")}
    assert lab_doc.select_one('meta[http-equiv="Content-Security-Policy"]')["content"] == (
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
    assert not lab_doc.select_one('script[src],link[rel=stylesheet]')
    llms = target("/llms.txt").read_text()
    assert all(s in llms for s in (home.title.string, SITE + AUTHOR_PATH, "背景与联系", edit, spec, SITE + eval_lab))
    verify_product(llms, full)
    print("OK: portfolio, featured reading lists, enterprise cases, lab links, CSP and social metadata.")
    assert profile.select_one('head meta[property="og:type"]')["content"] == "website"
    if target(PROFILE_SHARE_IMAGE).is_file():
        expected_share = {"og:image": SITE + PROFILE_SHARE_IMAGE, "og:image:type": "image/jpeg",
                          "og:image:width": "1586", "og:image:height": "992",
                          "og:image:alt": PROFILE_SHARE_ALT}
        for key, value in expected_share.items():
            matches = profile.select(f'head meta[property="{key}"]')
            assert len(matches) == 1 and matches[0]["content"] == value, key
    from blog_portfolio import DEMO_EDITABLE, DEMO_PATHS, DEMO_PREFIX, DEMO_SRC
    demo_exists = all(target(path).is_file() and target(path).stat().st_size for path in DEMO_PATHS)
    demo = profile.select_one("#ai-test-cases figure.work-demo")
    assert bool(demo) == demo_exists
    if demo:
        assert demo.select_one("figcaption").get_text(strip=True) == "完整演示｜从需求到执行证据"
        media = demo.select_one("video")
        assert (media["width"], media["height"], media["preload"], media["poster"]) == ("1920", "1080", "none", DEMO_PATHS[0])
        assert "controls" in media.attrs and "playsinline" in media.attrs and "autoplay" not in media.attrs
        assert media.select_one("source")["src"] == DEMO_SRC
        assert DEMO_SRC.startswith("https://github.com/zx490336534/zx490336534.github.io/releases/download/")
        assert DEMO_SRC.endswith("/ai-test-cases-demo-v6-xiaoxiao.mp4")
        captions = media.select_one("track")
        assert captions["src"] == DEMO_PATHS[1] and captions["srclang"] == "zh-CN" and "default" not in captions.attrs
        assert target(DEMO_PATHS[1]).read_text().startswith("WEBVTT")
        demo_text = demo.get_text(" ", strip=True)
        for proof in ("0:23｜需求和规范", "1:12｜对话增删改", "1:51｜核对导出", "2:32｜Codex 插件", "3:37｜实际执行", "4:04 保存结果", "模拟 DOM", "两次独立演示"):
            assert proof in demo_text, proof
        assert demo.select_one(f'a[href="{DEMO_SRC}"]')
        for asset in (DEMO_PREFIX + "-sample.csv", DEMO_PREFIX + "-sample.xmind", DEMO_EDITABLE):
            assert target(asset).is_file() and demo.select_one(f'a[download][href="{asset}"]'), asset
    assert not tool.select_one(f'a[href="{must_email}"]')
    assert "/videos/" in paths
    library = page("/videos/")
    manifest = json.loads((ROOT / "scripts/article_videos.json").read_text())
    expected = {p: v for p,v in manifest.items() if v.get("voice") == "zh-CN-XiaoxiaoNeural" and v.get("poster") and v.get("captions")}
    index = library.select(".vc-index .vc-index-play")
    assert len(index) == len(expected) + len(STANDALONE)
    assert library.select_one("h1").get_text(strip=True) == "视频系列"
    by_stem = {Path(path).stem: (path, video) for path, video in expected.items()}
    by_stem.update({slug: (ep.get("article") or watch_path(slug), ep) for slug, ep in STANDALONE.items()})
    matched = set()
    by_card = {}
    for card in library.select(".vc-card"):
        path = card.select_one("a")["href"]
        listing = page(path)
        assert listing.select_one("link[rel=canonical]")["href"] == SITE + path
        episodes = listing.select("[data-player-episode]")
        assert episodes and len({ep["data-player-episode"] for ep in episodes}) == len(episodes)
        assert [ep["data-player-episode"] for ep in episodes if ep.has_attr("aria-current")] == [episodes[0]["data-player-episode"]]
        for ep in episodes:
            key = ep["data-player-episode"]
            original, media = by_stem[key]
            assert ep["data-article"] == original
            assert ep["data-src"] == media["src"] and ep["data-poster"] == media["poster"] and ep["data-captions"] == media["captions"]
            assert ep["href"] == (watch_path(key) if key in WATCH or key in STANDALONE else original + "#article-video-title")
        first = episodes[0]
        assert listing.select_one("video source")["src"] == first["data-src"]
        assert listing.select_one("video track")["src"] == first["data-captions"]
        by_card[path] = [ep["data-player-episode"] for ep in episodes]
    for link in index:
        path, episode = link["data-player-url"].split("?episode=")
        assert episode in by_card[path] and episode not in matched
        matched.add(episode)
    assert matched == set(by_stem)
    assert set(path for path in (item for group in by_card.values() for item in group)) == matched
    for item in json.loads((ROOT / "scripts/series_catalog.json").read_text()):
        series_url = f"/series/{item['id']}/"
        series_pg = page(series_url)
        listing = json.loads(series_pg.select_one('script[type="application/ld+json"]').string)["@graph"][0]["mainEntity"]
        chapters = [SITE + a["href"] for a in series_pg.select(".series-chapter-link")]
        assert listing["numberOfItems"] == len(chapters)
        assert [item["url"] for item in listing["itemListElement"]] == chapters
        assert series_pg.select_one('.article-path a[href="/"]')
        assert series_pg.select_one(f'.article-path a[href="/series/#topic-{item["section"]}"]')
        video_link = series_pg.select_one('.series-start-links a[href^="/videos/#"]')
        order = [Path(chapter).stem for group in item["groups"] for chapter in group["chapters"] if chapter in expected]
        assert order == by_card.get(f"/videos/series/{item['id']}/", [])
        if video_link:
            assert library.find(id=video_link["href"].split("#",1)[1]), series_url
    for original, entry in expected.items():
        article_video = page(original).select_one(".article-video video")
        assert article_video.select_one("source")["src"] == entry["src"]
        assert article_video.select_one("track")["src"] == entry["captions"]
    for slug in list(WATCH) + list(STANDALONE):
        watch = page(watch_path(slug))
        v = json.loads(watch.select_one('script[type="application/ld+json"]').string)["@graph"][0]
        assert {a["href"] for a in watch.select("[data-watch-offset]")} == {c["url"].removeprefix(SITE + watch_path(slug)) for c in v["hasPart"]}
        clips = v["hasPart"]
        assert clips and len({c["startOffset"] for c in clips}) == len(clips)
        total = expected[f"/article/{slug}.html"]["duration"] if slug in WATCH else STANDALONE[slug]["duration"]
        assert v["duration"] == f"PT{total}S"
        assert clips[0]["startOffset"] == 0
        for index, clip in enumerate(clips):
            right = clips[index + 1]["startOffset"] if index + 1 < len(clips) else total
            assert clip["startOffset"] < clip["endOffset"] == right <= total, (slug, clip)
        assert watch.select_one('meta[property="og:image"]')["content"] == v["thumbnailUrl"][0]
    # Include legacy listings outside the sitemap. Deliberate /page/ aliases share a canonical.
    titles, descriptions = {}, {}
    for section in ("archives", "tags", "categories"):
        for file in (ROOT / section).rglob("index.html"):
            doc = BeautifulSoup(file.read_text().partition("</head>")[0], "lxml")
            if doc.select_one('meta[name="robots"][content*="noindex"]'):
                continue
            for index, value in ((titles, doc.title.string), (descriptions, doc.select_one('meta[name="description"]')["content"])):
                assert value and value not in index, (file, index.get(value))
                index[value] = file
    verify_calendar_archive(calendar)
    verify_legacy_tag_pages()
    for i in range(2, (len(articles) + 9)//10 + 1):
        alias, primary = page(f"/page/{i}/"), page(f"/archives/page/{i}/")
        assert alias.select_one('link[rel=canonical]')["href"] == SITE + f"/archives/page/{i}/"
        assert [a["href"] for a in alias.select(".post-list .row-title")] == [a["href"] for a in primary.select(".post-list .row-title")]
    for img in home.select(".front-media img[srcset]"):
        for part in img["srcset"].split(","):
            path, width = part.split()
            assert target(path).stat().st_size <= target(img["src"]).stat().st_size
            if path.startswith("/images/article-covers/"):
                assert dimensions(path, ROOT)[0] == int(width[:-1])
    for old, new in REDIRECTS.items():
        stub = page(old)
        assert stub.select_one('link[rel="canonical"]')["href"] == SITE + new, old
        assert stub.select_one('meta[http-equiv="refresh"]')["content"] == f"0; url={SITE + new}", old
        assert stub.select_one('meta[name="robots"]')["content"] == "noindex", old
        assert stub.select_one("a")["href"] == SITE + new, old
        assert target(new).exists(), (old, new)
        assert old not in paths, old
    print(f"OK: {len(REDIRECTS)} legacy redirect stubs resolve to live pages and stay out of the sitemap.")
    print(f"OK: {len(expected)} Xiaoxiao library entries; 25-series navigation; exact archive alias consolidation; footer contacts.")
    assert sum(guide_counts.values()) == len(articles)
    print(f"OK: {len(seen_questions)}/{len(articles)} distinct reviewed questions with visible answers and source links.")
    print("OK: cited article reading leads: " + ", ".join(f"{k}={v}" for k, v in sorted(guide_counts.items())))
    print(f"OK: {len(paths)} canonical sitemap routes; {len(articles)} articles; {len(EVIDENCE)} evidence cards; {len(WATCH)} complete watch transcripts.")


if __name__ == "__main__":
    main()
